// The calls of llama.cpp b12927 that answer one photo with Qwen3.5-4B, in the order and with the
// settings of the b12927 llama-server that produced the records of qwen3.5-4b-q4_k_m-a3. The same
// file builds for the phone (the XCFramework) and on the PC (the release's Linux libraries), so a
// reply on the PC that equals a recorded one shows the calls are the server's.

#ifndef LOCAL_MODEL_H
#define LOCAL_MODEL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct lm_model lm_model;

typedef struct {
    char *text;               // the generated text without the end token, NUL-terminated
    size_t text_len;          // its length in bytes; the text may contain NUL bytes
    const char *stop_reason;  // "end_turn" or "max_tokens", static
    int32_t prompt_tokens;    // text and image tokens of the prompt (the record's input tokens)
    int32_t output_tokens;    // sampled tokens, the end token included (the record's output tokens)
    int32_t *prompt_ids;      // prompt_tokens ids; -1 for an image token
    int32_t *output_ids;      // output_tokens ids
    int32_t *batch_pos_max;   // before each text batch of the prompt: the top position in memory
    int32_t n_batches;        // entries of batch_pos_max
    double image_ms;          // encoding the image and decoding its embeddings
    double prompt_ms;         // the whole prompt, image included
    double generate_ms;       // sampling and decoding the output tokens
} lm_result;

// Loads the model and the image encoder and creates the context. backend_dir is the directory of
// the ggml backend libraries of a build that loads them at run time (the PC release); NULL for a
// build that links them (the phone). cpu_only false keeps the server's choice: every layer and the
// image encoder on a GPU when the build has one; the PC release has none, so the PC cells ran on
// the CPU this way. cpu_only true keeps both on the CPU. llama.cpp's log lines go to log_path,
// appended, or to stderr when it is NULL; the phone keeps no stderr. Returns NULL and writes err on
// failure.
lm_model *lm_open(const char *model_path, const char *mmproj_path, const char *backend_dir,
                  bool cpu_only, const char *log_path, char *err, size_t err_len);

// One call from an empty context: the image file (PNG bytes, decoded by llama.cpp), the chat
// prompt as the server's template rendered it with mtmd's media marker in place of the image, and
// at most max_tokens sampled tokens. Returns 0 and fills out, or -1 and writes err.
//
// The err of a failed lm_open or lm_run ends with the first error line llama.cpp logged during
// that call, so the reason for a failed load or decode survives where the log is not kept.
int lm_run(lm_model *m, const uint8_t *image, size_t image_len, const char *prompt,
           size_t prompt_len, int32_t max_tokens, lm_result *out, char *err, size_t err_len);

void lm_result_free(lm_result *r);
void lm_close(lm_model *m);

#ifdef __cplusplus
}
#endif

#endif
