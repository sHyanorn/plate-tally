// Line numbers below are in llama.cpp at 76500211950d5337bc5750df4dd98e8584ed1384 (tag b12927).
// Every setting is the value the server ran with under the flags of amendment 1; where common/
// would pass the llama default, the field is still set, so a changed default cannot change a run.

#include "local_model.h"

#include <math.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if __has_include(<llama/llama.h>)
#include <llama/llama.h>
#include <llama/mtmd-helper.h>
#include <llama/mtmd.h>
#else
#include "llama.h"
#include "mtmd-helper.h"
#include "mtmd.h"
#endif

enum {
    N_THREADS = 4,  // --threads 4 --threads-batch 4 (amendment 1)
    N_CTX = 4096,   // --ctx-size 4096 --parallel 1
    N_BATCH = 2048, // common_params defaults
    N_UBATCH = 512,
    SEQ = 0,        // the server's only slot
    MAX_BATCHES = 64,
};

// The server ends a prompt batch when 4 + n_ubatch or 4 tokens of the prompt remain, so that it can
// checkpoint the recurrent state before them (server-context.cpp 4488 to 4507). The split changes
// how the recurrent layers of Qwen3.5 chunk their input, so the client splits the same way.
static const int32_t CHECKPOINT_OFFSETS[] = {4 + N_UBATCH, 4};

struct lm_model {
    struct llama_model *model;
    struct llama_context *ctx;
    mtmd_context *mctx;
    struct llama_batch_ext *batch;
};

// llama.cpp, ggml and mtmd log through process-wide callbacks, also from worker threads, so the
// log state is global and locked. A failed call logs its reason as an error line; the client's
// own error only says which call failed.
static pthread_mutex_t g_log_lock = PTHREAD_MUTEX_INITIALIZER;
static FILE *g_log_file;   // NULL: stderr
static char g_reason[512]; // the first error line logged since lm_open or lm_run began
static bool g_reason_open; // the last line was that error, so a continuation extends it

static void log_line(enum ggml_log_level level, const char *text, void *user_data) {
    (void)user_data;
    pthread_mutex_lock(&g_log_lock);
    FILE *f = g_log_file != NULL ? g_log_file : stderr;
    fputs(text, f);
    fflush(f); // a phone run can end in a memory kill; the lines before it must be on disk
    if (level == GGML_LOG_LEVEL_ERROR && g_reason[0] == '\0') {
        snprintf(g_reason, sizeof(g_reason), "%s", text);
        g_reason_open = true;
    } else if (level == GGML_LOG_LEVEL_CONT && g_reason_open) {
        const size_t n = strlen(g_reason);
        snprintf(g_reason + n, sizeof(g_reason) - n, "%s", text);
    } else if (level != GGML_LOG_LEVEL_CONT) {
        g_reason_open = false;
    }
    pthread_mutex_unlock(&g_log_lock);
}

static void reset_reason(void) {
    pthread_mutex_lock(&g_log_lock);
    g_reason[0] = '\0';
    g_reason_open = false;
    pthread_mutex_unlock(&g_log_lock);
}

// Writes the message, then the library's reason if it logged one during this call.
static void set_err(char *err, size_t err_len, const char *fmt, ...) {
    if (err == NULL || err_len == 0) {
        return;
    }
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(err, err_len, fmt, ap);
    va_end(ap);
    pthread_mutex_lock(&g_log_lock);
    if (g_reason[0] != '\0') {
        const size_t n = strlen(err);
        snprintf(err + n, err_len - n, "; llama.cpp logged: %s", g_reason);
    }
    pthread_mutex_unlock(&g_log_lock);
    for (size_t n = strlen(err); n > 0 && (err[n - 1] == '\n' || err[n - 1] == ' '); n--) {
        err[n - 1] = '\0';
    }
}

static double ms_since(int64_t t0_us) { return (double)(ggml_time_us() - t0_us) / 1000.0; }

// An empty list: no device for offloading, as `--device none` gives.
static ggml_backend_dev_t NO_DEVICES[] = {NULL};

// common_model_params_to_llama (common.cpp) with the server's common_params; cpu_only replaces
// the server's device choice with none.
static struct llama_model_params model_params(bool cpu_only) {
    struct llama_model_params p = llama_model_default_params();
    p.devices = cpu_only ? NO_DEVICES : NULL; // NULL: every GPU the build has
    p.tensor_buft_overrides = NULL;
    p.n_gpu_layers = cpu_only ? 0 : -1; // -1 is common's default: all layers on that GPU
    p.split_mode = LLAMA_SPLIT_MODE_LAYER;
    p.load_mode = LLAMA_LOAD_MODE_AUTO; // the file is memory-mapped
    p.lazy_mode = LLAMA_LAZY_MODE_AUTO;
    p.main_gpu = 0;
    p.tensor_split = NULL;
    p.progress_callback = NULL;
    p.progress_callback_user_data = NULL;
    p.kv_overrides = NULL;
    p.vocab_only = false;
    p.check_tensors = false;
    p.use_extra_bufts = true; // weight repacking for the CPU kernels, as the server
    p.no_host = false;
    p.no_alloc = false;
    p.load_mtp = false;
    return p;
}

// common_context_params_to_llama (common.cpp) with the server's common_params; n_outputs_max is
// the value server_output_limits gives without speculative decoding (server-context.cpp 50 to 70).
static struct llama_context_params context_params(void) {
    struct llama_context_params p = llama_context_default_params();
    p.n_ctx = N_CTX;
    p.n_batch = N_BATCH;
    p.n_ubatch = N_UBATCH;
    p.n_seq_max = 1;
    p.n_rs_seq = 0;
    p.n_outputs_max = 1;
    p.n_outputs_max_per_seq = 1;
    p.n_threads = N_THREADS;
    p.n_threads_batch = N_THREADS;
    p.rope_scaling_type = LLAMA_ROPE_SCALING_TYPE_UNSPECIFIED;
    p.pooling_type = LLAMA_POOLING_TYPE_UNSPECIFIED;
    p.attention_type = LLAMA_ATTENTION_TYPE_UNSPECIFIED;
    p.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_AUTO;
    p.rope_freq_base = 0.0f;
    p.rope_freq_scale = 0.0f;
    p.yarn_ext_factor = -1.0f;
    p.yarn_attn_factor = -1.0f;
    p.yarn_beta_fast = -1.0f;
    p.yarn_beta_slow = -1.0f;
    p.yarn_orig_ctx = 0;
    p.cb_eval = NULL;
    p.cb_eval_user_data = NULL;
    p.type_k = GGML_TYPE_F16;
    p.type_v = GGML_TYPE_F16;
    p.moe_cache_size = 0;
    p.moe_cache_cpu_share = 0.0f;
    p.embeddings = false;
    p.offload_kqv = true;
    p.no_perf = false;
    p.op_offload = true;
    p.swa_full = false;
    p.kv_unified = false;
    p.samplers = NULL; // backend sampling is off by default
    p.n_samplers = 0;
    return p;
}

// The server's mtmd_context_params (server-context.cpp 1279 to 1294).
static struct mtmd_context_params mtmd_params(bool cpu_only) {
    struct mtmd_context_params p = mtmd_context_params_default();
    p.use_gpu = !cpu_only; // the server's true: a GPU when the build has one
    p.device = NULL;
    p.print_timings = false;
    p.n_threads = N_THREADS;
    p.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_AUTO;
    p.warmup = true;
    p.image_min_tokens = -1;
    p.image_max_tokens = -1;
    p.batch_max_tokens = 1024;
    p.media_marker = mtmd_default_marker();
    return p;
}

static int decode(lm_model *m, const char *what, char *err, size_t err_len) {
    const int32_t ret = llama_process(m->ctx, LLAMA_PROCESS_TYPE_DECODE, m->batch);
    if (ret != 0) {
        set_err(err, err_len,
                "decoding %s failed: expected llama_process to return 0, it returned %d", what,
                ret);
        return -1;
    }
    return 0;
}

// One token into the batch at pos, its logits wanted or not. Returns its index in the batch, or -1
// and writes err. The setters fail only for an index the batch does not have.
static int32_t add_token(lm_model *m, llama_token token, llama_pos pos, bool logits, char *err,
                         size_t err_len) {
    const int32_t idx = llama_batch_ext_add_token(m->batch, SEQ, token);
    if (idx < 0) {
        set_err(err, err_len,
                "expected room in the batch for token %d, llama_batch_ext_add_token returned %d",
                token, idx);
        return -1;
    }
    llama_batch_ext_set_pos(m->batch, idx, &pos);
    if (logits) {
        llama_batch_ext_set_output_logits(m->batch, idx, true);
    }
    return idx;
}

// The warmup of common_init_from_params (common.cpp 1514 to 1555): BOS and EOS decoded once, then
// the memory cleared, as the server did before its first request.
static int warmup(lm_model *m, char *err, size_t err_len) {
    const struct llama_vocab *vocab = llama_model_get_vocab(m->model);
    llama_token tokens[2];
    int32_t n = 0;
    if (llama_vocab_bos(vocab) != LLAMA_TOKEN_NULL) {
        tokens[n++] = llama_vocab_bos(vocab);
    }
    if (llama_vocab_eos(vocab) != LLAMA_TOKEN_NULL) {
        tokens[n++] = llama_vocab_eos(vocab);
    }
    if (n == 0) {
        tokens[n++] = 0;
    }
    const int32_t n_embd_out = llama_model_n_embd_out(m->model);
    float *zeros = calloc((size_t)n_embd_out, sizeof(float));
    if (zeros == NULL) {
        set_err(err, err_len, "warmup: out of memory for %d floats", n_embd_out);
        return -1;
    }
    llama_batch_ext_clear(m->batch);
    int rc = 0;
    for (int32_t i = 0; i < n; i++) {
        const int32_t idx = add_token(m, tokens[i], i, i == n - 1, err, err_len);
        if (idx < 0) {
            rc = -1;
            break;
        }
        // common_batch_set_zero_state; a context without a state input ignores it
        const struct llama_embd state = {zeros, 1, (size_t)n_embd_out};
        llama_batch_ext_set_embd_state(m->batch, idx, state);
    }
    if (rc == 0) {
        rc = decode(m, "the warmup tokens", err, err_len);
    }
    free(zeros);
    if (rc != 0) {
        return -1;
    }
    llama_memory_clear(llama_get_memory(m->ctx), true);
    llama_synchronize(m->ctx);
    llama_perf_context_reset(m->ctx);
    return 0;
}

// Points the log at path, or at stderr for NULL, and closes the file it wrote before.
static int set_log_file(const char *path, char *err, size_t err_len) {
    FILE *f = NULL;
    if (path != NULL && (f = fopen(path, "a")) == NULL) {
        set_err(err, err_len, "could not open the log file: expected a writable path, got %s",
                path);
        return -1;
    }
    pthread_mutex_lock(&g_log_lock);
    FILE *old = g_log_file;
    g_log_file = f;
    pthread_mutex_unlock(&g_log_lock);
    if (old != NULL) {
        fclose(old);
    }
    return 0;
}

lm_model *lm_open(const char *model_path, const char *mmproj_path, const char *backend_dir,
                  bool cpu_only, const char *log_path, char *err, size_t err_len) {
    reset_reason();
    if (set_log_file(log_path, err, err_len) != 0) {
        return NULL;
    }
    llama_log_set(log_line, NULL); // ggml's log too
    mtmd_helper_log_set(log_line, NULL); // mtmd's log too
    if (backend_dir != NULL) {
        // Before llama_backend_init, which loads the backends next to the executable only when
        // none is registered: the server found them next to itself, the client is elsewhere.
        ggml_backend_load_all_from_path(backend_dir);
    }
    llama_backend_init();

    lm_model *m = calloc(1, sizeof(*m));
    if (m == NULL) {
        set_err(err, err_len, "out of memory for the model handle");
        return NULL;
    }
    m->model = llama_model_load_from_file(model_path, model_params(cpu_only));
    if (m->model == NULL) {
        set_err(err, err_len,
                "could not load the model: expected a GGUF file llama.cpp b12927 reads at %s, "
                "loading it failed",
                model_path);
        lm_close(m);
        return NULL;
    }
    if (llama_model_has_encoder(m->model)) {
        set_err(err, err_len, "expected a decoder-only model at %s, it has an encoder", model_path);
        lm_close(m);
        return NULL;
    }
    m->ctx = llama_init_from_model(m->model, context_params());
    if (m->ctx == NULL) {
        set_err(err, err_len,
                "could not create the context: expected %d tokens of context to fit, "
                "llama_init_from_model returned NULL",
                N_CTX);
        lm_close(m);
        return NULL;
    }
    m->batch = llama_batch_ext_init(m->ctx);
    if (m->batch == NULL || warmup(m, err, err_len) != 0) {
        if (m->batch == NULL) {
            set_err(err, err_len, "llama_batch_ext_init returned NULL");
        }
        lm_close(m);
        return NULL;
    }
    m->mctx = mtmd_init_from_file(mmproj_path, m->model, mtmd_params(cpu_only));
    if (m->mctx == NULL) {
        set_err(err, err_len,
                "could not load the image encoder: expected a GGUF file mtmd reads at %s, "
                "mtmd_init_from_file returned NULL",
                mmproj_path);
        lm_close(m);
        return NULL;
    }
    return m;
}

void lm_close(lm_model *m) {
    if (m == NULL) {
        return;
    }
    if (m->mctx != NULL) {
        mtmd_free(m->mctx);
    }
    if (m->batch != NULL) {
        llama_batch_ext_free(m->batch);
    }
    if (m->ctx != NULL) {
        llama_free(m->ctx);
    }
    if (m->model != NULL) {
        llama_model_free(m->model);
    }
    free(m);
    // The defaults write to stderr; nothing may write to the file after it is closed.
    llama_log_set(NULL, NULL);
    mtmd_helper_log_set(NULL, NULL);
    set_log_file(NULL, NULL, 0);
}

void lm_result_free(lm_result *r) {
    if (r == NULL) {
        return;
    }
    free(r->text);
    free(r->prompt_ids);
    free(r->output_ids);
    free(r->batch_pos_max);
    memset(r, 0, sizeof(*r));
}

// The chain common_sampler_init builds (sampling.cpp 213 to 415) for the request of the records:
// temperature 0 and top_k 1 from the request, every other value the server's default. The last
// sampler is temperature at 0, so the chain ends in greedy.
// llama.cpp returns NULL for a sampler it cannot create.
static int chain_add(struct llama_sampler *chain, struct llama_sampler *s, const char *name,
                     char *err, size_t err_len) {
    if (s == NULL) {
        set_err(err, err_len, "could not create the %s sampler: llama.cpp returned NULL", name);
        return -1;
    }
    llama_sampler_chain_add(chain, s);
    return 0;
}

static struct llama_sampler *sampler_chain(const struct llama_vocab *vocab, char *err,
                                           size_t err_len) {
    struct llama_sampler_chain_params cp = llama_sampler_chain_default_params();
    cp.no_perf = false;
    struct llama_sampler *chain = llama_sampler_chain_init(cp);
    if (chain == NULL) {
        set_err(err, err_len, "could not create the sampler chain: llama.cpp returned NULL");
        return NULL;
    }
    const int32_t n_vocab = llama_vocab_n_tokens(vocab);

    int32_t n_suppress = 0;
    const llama_token *suppress = llama_vocab_get_suppress_tokens(vocab, &n_suppress);
    if (n_suppress > 0) {
        llama_logit_bias *bias = malloc((size_t)n_suppress * sizeof(*bias));
        if (bias == NULL) {
            set_err(err, err_len, "out of memory for %d logit biases", n_suppress);
            llama_sampler_free(chain);
            return NULL;
        }
        for (int32_t i = 0; i < n_suppress; i++) {
            bias[i] = (llama_logit_bias){suppress[i], -INFINITY};
        }
        const int rc = chain_add(chain, llama_sampler_init_logit_bias(n_vocab, n_suppress, bias),
                                 "logit bias", err, err_len);
        free(bias);
        if (rc != 0) {
            llama_sampler_free(chain);
            return NULL;
        }
    }
    const char *breakers[] = {"\n", ":", "\"", "*"};
    // || stops at the first failure, so no sampler is created after it.
    if (chain_add(chain, llama_sampler_init_penalties(n_vocab, 64, 1.0f, 0.0f, 0.0f), "penalties",
                  err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_dry(vocab, 0.0f, 1.75f, 2, 64, breakers, 4), "dry",
                  err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_top_n_sigma(-1.0f), "top_n_sigma", err, err_len) !=
            0 ||
        chain_add(chain, llama_sampler_init_top_k(1), "top_k", err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_typical(1.0f, 0), "typical", err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_top_p(0.95f, 0), "top_p", err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_min_p(0.05f, 0), "min_p", err, err_len) != 0 ||
        chain_add(chain, llama_sampler_init_xtc(0.0f, 0.10f, 0, LLAMA_DEFAULT_SEED), "xtc", err,
                  err_len) != 0 ||
        chain_add(chain, llama_sampler_init_temp_ext(0.0f, 0.0f, 1.0f), "temp_ext", err,
                  err_len) != 0 ||
        chain_add(chain, llama_sampler_init_greedy(), "greedy", err, err_len) != 0) {
        llama_sampler_free(chain);
        return NULL;
    }
    return chain;
}

// common_sampler_sample (sampling.cpp 614 to 650) without grammar and reasoning budget, which the
// server did not create for these requests: every logit of the output at idx through the chain.
static int sample(struct llama_context *ctx, struct llama_sampler *chain, llama_token_data *cur,
                  int32_t n_vocab, int32_t idx, llama_token *token, char *err, size_t err_len) {
    llama_synchronize(ctx);
    const float *logits = llama_get_logits_ith(ctx, idx);
    if (logits == NULL) {
        set_err(err, err_len, "expected the logits of output %d, llama_get_logits_ith returned NULL",
                idx);
        return -1;
    }
    for (llama_token t = 0; t < n_vocab; t++) {
        cur[t] = (llama_token_data){t, logits[t], 0.0f};
    }
    llama_token_data_array cur_p = {cur, (size_t)n_vocab, -1, false};
    llama_sampler_apply(chain, &cur_p);
    *token = cur_p.data[cur_p.selected].id;
    return 0;
}

typedef struct {
    char *data;
    size_t len, cap;
} text_buf;

static int append_piece(text_buf *b, const struct llama_vocab *vocab, llama_token token) {
    for (;;) {
        // special = false: the server renders a token as text with special set only for its
        // preserved tokens (server-context.cpp 4792 to 4795, 4877); see the result's limits.
        const int32_t n = llama_token_to_piece(vocab, token, b->data + b->len,
                                               (int32_t)(b->cap - b->len - 1), 0, false);
        if (n >= 0) {
            b->len += (size_t)n;
            b->data[b->len] = '\0';
            return 0;
        }
        const size_t cap = b->cap * 2 + (size_t)(-n);
        char *data = realloc(b->data, cap);
        if (data == NULL) {
            return -1;
        }
        b->data = data;
        b->cap = cap;
    }
}

typedef struct {
    lm_model *m;
    lm_result *out;
    llama_pos pos;   // the next position, as server_tokens::pos_next
    int32_t done;    // prompt tokens decoded or added to the batch
    int32_t n_batch; // tokens in the current text batch
    int32_t last_n;  // tokens in the last text batch decoded
    char *err;
    size_t err_len;
} prompt_state;

static int flush_text(prompt_state *s) {
    if (s->n_batch == 0) {
        return 0;
    }
    if (s->out->n_batches == MAX_BATCHES) {
        set_err(s->err, s->err_len, "expected at most %d prompt batches, the prompt needs more",
                MAX_BATCHES);
        return -1;
    }
    // The value the server logs as pos_max on its main/do_checkpoint line before each text batch.
    s->out->batch_pos_max[s->out->n_batches++] =
        llama_memory_seq_pos_max(llama_get_memory(s->m->ctx), SEQ);
    s->last_n = s->n_batch;
    s->n_batch = 0;
    return decode(s->m, "a text batch of the prompt", s->err, s->err_len);
}

// server-context.cpp 4442 to 4508: text tokens fill the batch until n_batch, the end of the chunk,
// or a checkpoint offset before the end of the prompt.
static int add_text(prompt_state *s, const llama_token *tokens, size_t n_tokens) {
    for (size_t i = 0; i < n_tokens; i++) {
        if (s->n_batch == 0) {
            llama_batch_ext_clear(s->m->batch);
        }
        const int32_t left = s->out->prompt_tokens - s->done - 1; // after this token
        if (add_token(s->m, tokens[i], s->pos, left == 0, s->err, s->err_len) < 0) {
            return -1;
        }
        s->out->prompt_ids[s->done] = tokens[i];
        s->pos++;
        s->done++;
        s->n_batch++;
        bool split = s->n_batch == N_BATCH;
        for (size_t k = 0; k < sizeof(CHECKPOINT_OFFSETS) / sizeof(CHECKPOINT_OFFSETS[0]); k++) {
            const int32_t offset = CHECKPOINT_OFFSETS[k];
            const int32_t n_last = offset < N_BATCH ? offset : N_BATCH;
            split = split || left == n_last;
        }
        if (split && flush_text(s) != 0) {
            return -1;
        }
    }
    return flush_text(s); // a text chunk ends its batch: the next chunk is an image
}

// process_mtmd_chunk (server-context.cpp 903 to 1016): the image is encoded alone and its
// embeddings decoded by mtmd's helper in batches of n_batch, before any text that follows it.
static int add_image(prompt_state *s, const mtmd_input_chunk *chunk) {
    const int64_t t0 = ggml_time_us();
    mtmd_batch *mb = mtmd_batch_init(s->m->mctx);
    if (mb == NULL) {
        set_err(s->err, s->err_len, "mtmd_batch_init returned NULL");
        return -1;
    }
    int32_t rc = mtmd_batch_add_chunk(mb, chunk);
    if (rc == 0) {
        rc = mtmd_batch_encode(mb);
    }
    float *embd = rc == 0 ? mtmd_batch_get_output_embd(mb, chunk) : NULL;
    if (embd == NULL) {
        set_err(s->err, s->err_len,
                "encoding the image failed: expected 0 and its embeddings, mtmd returned %d%s", rc,
                rc == 0 ? " and no embeddings" : "");
        mtmd_batch_free(mb);
        return -1;
    }
    llama_pos next = 0;
    rc = mtmd_helper_decode_image_chunk(s->m->mctx, s->m->ctx, chunk, embd, s->pos, SEQ,
                                        (int32_t)llama_n_batch(s->m->ctx), &next, NULL, NULL);
    mtmd_batch_free(mb);
    if (rc != 0) {
        set_err(s->err, s->err_len, "decoding the image failed: expected 0, mtmd returned %d", rc);
        return -1;
    }
    const size_t n = mtmd_input_chunk_get_n_tokens(chunk);
    for (size_t i = 0; i < n; i++) {
        s->out->prompt_ids[s->done++] = LLAMA_TOKEN_NULL;
    }
    s->pos = next;
    s->out->image_ms += ms_since(t0);
    return 0;
}

static int run_prompt(prompt_state *s, const mtmd_input_chunks *chunks) {
    const size_t n_chunks = mtmd_input_chunks_size(chunks);
    for (size_t c = 0; c < n_chunks; c++) {
        const mtmd_input_chunk *chunk = mtmd_input_chunks_get(chunks, c);
        if (mtmd_input_chunk_get_type(chunk) == MTMD_INPUT_CHUNK_TYPE_TEXT) {
            size_t n = 0;
            const llama_token *tokens = mtmd_input_chunk_get_tokens_text(chunk, &n);
            if (add_text(s, tokens, n) != 0) {
                return -1;
            }
        } else if (mtmd_input_chunk_get_type(chunk) == MTMD_INPUT_CHUNK_TYPE_IMAGE) {
            if (add_image(s, chunk) != 0) {
                return -1;
            }
        } else {
            set_err(s->err, s->err_len, "expected text and image chunks, chunk %zu is of type %d",
                    c, (int)mtmd_input_chunk_get_type(chunk));
            return -1;
        }
    }
    return 0;
}

static int generate(lm_model *m, lm_result *out, llama_pos pos, int32_t idx, int32_t max_tokens,
                    char *err, size_t err_len) {
    const struct llama_vocab *vocab = llama_model_get_vocab(m->model);
    const int32_t n_vocab = llama_vocab_n_tokens(vocab);
    struct llama_sampler *chain = sampler_chain(vocab, err, err_len);
    llama_token_data *cur = malloc((size_t)n_vocab * sizeof(*cur));
    text_buf text = {malloc(256), 0, 256};
    out->output_ids = malloc((size_t)max_tokens * sizeof(*out->output_ids));
    int rc = -1;
    if (chain == NULL || cur == NULL || text.data == NULL || out->output_ids == NULL) {
        if (chain != NULL) {
            set_err(err, err_len, "out of memory for sampling %d tokens", max_tokens);
        }
        goto done;
    }
    text.data[0] = '\0';
    for (;;) {
        llama_token token = LLAMA_TOKEN_NULL;
        if (sample(m->ctx, chain, cur, n_vocab, idx, &token, err, err_len) != 0) {
            goto done;
        }
        llama_sampler_accept(chain, token);
        out->output_ids[out->output_tokens++] = token;
        // server-context.cpp 2178 to 2259: the end token stops (end_turn) even as the last one
        // the budget allows; its text never reaches the reply.
        if (llama_vocab_is_eog(vocab, token)) {
            out->stop_reason = "end_turn";
            break;
        }
        if (append_piece(&text, vocab, token) != 0) {
            set_err(err, err_len, "out of memory for the reply text");
            goto done;
        }
        if (out->output_tokens == max_tokens) {
            out->stop_reason = "max_tokens";
            break;
        }
        llama_batch_ext_clear(m->batch);
        if (add_token(m, token, pos, true, err, err_len) < 0) {
            goto done;
        }
        pos++;
        idx = 0;
        if (decode(m, "an output token", err, err_len) != 0) {
            goto done;
        }
    }
    out->text = text.data;
    out->text_len = text.len;
    text.data = NULL;
    rc = 0;
done:
    free(text.data);
    free(cur);
    if (chain != NULL) {
        llama_sampler_free(chain);
    }
    return rc;
}

int lm_run(lm_model *m, const uint8_t *image, size_t image_len, const char *prompt,
           size_t prompt_len, int32_t max_tokens, lm_result *out, char *err, size_t err_len) {
    memset(out, 0, sizeof(*out));
    reset_reason();
    if (max_tokens < 1) {
        set_err(err, err_len, "expected max_tokens of at least 1, got %d", max_tokens);
        return -1;
    }
    // The server keeps no prompt cache (--no-cache-prompt --cache-ram 0): each call starts empty.
    llama_memory_clear(llama_get_memory(m->ctx), true);

    // process_mtmd_prompt (server-common.cpp 1146 to 1188).
    struct mtmd_helper_bitmap_wrapper bmp = mtmd_helper_bitmap_init_from_buf(
        m->mctx, image, image_len, false, mtmd_helper_init_opt_default());
    if (bmp.bitmap == NULL) {
        set_err(err, err_len,
                "could not decode the image: expected an image file, got %zu bytes that mtmd "
                "cannot read",
                image_len);
        return -1;
    }
    char *text = malloc(prompt_len + 1);
    mtmd_input_chunks *chunks = mtmd_input_chunks_init();
    int rc = -1;
    if (text == NULL || chunks == NULL) {
        set_err(err, err_len, "out of memory for the prompt");
        goto done;
    }
    memcpy(text, prompt, prompt_len);
    text[prompt_len] = '\0';
    const mtmd_input_text input = {text, prompt_len, true, true}; // add_special, parse_special
    const mtmd_bitmap *bitmaps[] = {bmp.bitmap};
    const int32_t tok = mtmd_tokenize(m->mctx, chunks, &input, bitmaps, 1);
    if (tok != 0) {
        set_err(err, err_len,
                "could not tokenize the prompt: expected one media marker %s for one image, "
                "mtmd_tokenize returned %d",
                mtmd_default_marker(), tok);
        goto done;
    }
    const size_t n_chunks = mtmd_input_chunks_size(chunks);
    const mtmd_input_chunk *last =
        n_chunks > 0 ? mtmd_input_chunks_get(chunks, n_chunks - 1) : NULL;
    if (last == NULL || mtmd_input_chunk_get_type(last) != MTMD_INPUT_CHUNK_TYPE_TEXT) {
        set_err(err, err_len, "expected the prompt to end in text after the image, it ends in %s",
                last == NULL ? "nothing" : "an image");
        goto done;
    }
    out->prompt_tokens = (int32_t)mtmd_helper_get_n_tokens(chunks);
    out->prompt_ids = malloc((size_t)out->prompt_tokens * sizeof(*out->prompt_ids));
    out->batch_pos_max = malloc(MAX_BATCHES * sizeof(*out->batch_pos_max));
    if (out->prompt_ids == NULL || out->batch_pos_max == NULL) {
        set_err(err, err_len, "out of memory for %d prompt tokens", out->prompt_tokens);
        goto done;
    }
    if (out->prompt_tokens + max_tokens > N_CTX) {
        set_err(err, err_len, "expected the prompt and the reply within %d tokens, they need %d",
                N_CTX, out->prompt_tokens + max_tokens);
        goto done;
    }

    const int64_t t0 = ggml_time_us();
    prompt_state s = {m, out, 0, 0, 0, 0, err, err_len};
    if (run_prompt(&s, chunks) != 0) {
        goto done;
    }
    out->prompt_ms = ms_since(t0);
    const int64_t t1 = ggml_time_us();
    // The last text batch ends with the prompt's last token, the one output of that batch.
    if (generate(m, out, s.pos, s.last_n - 1, max_tokens, err, err_len) != 0) {
        goto done;
    }
    out->generate_ms = ms_since(t1);
    rc = 0;
done:
    if (rc != 0) {
        lm_result_free(out);
    }
    if (chunks != NULL) {
        mtmd_input_chunks_free(chunks);
    }
    free(text);
    mtmd_bitmap_free(bmp.bitmap);
    return rc;
}
