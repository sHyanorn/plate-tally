// Command-line shell of the local client for the PC and the hosted runner: one process loads the
// model once and answers the calls of a list in order, as one llama-server session did.
//
//   check [--cpu] [--log FILE] MODEL MMPROJ BACKEND_DIR PROMPT_FILE CALLS_TSV OUT_JSONL
//
// CALLS_TSV has one call per line: a key, a tab, the path of the image file. Each answer is one
// JSON line in OUT_JSONL; the reply text is hex so its bytes survive whatever they are. BACKEND_DIR
// is "-" for a build that links its backends. Without --cpu the client takes the server's device
// choice, which on the PC release is its CPU; --cpu keeps a GPU build on the CPU. --log appends
// llama.cpp's log to FILE instead of stderr. Exit 0: every call answered; 1: a call failed;
// 2: the model, the prompt or the list could not be read.

#define _POSIX_C_SOURCE 200809L // strtok_r, gmtime_r

#include "local_model.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { MAX_TOKENS = 600 }; // the protocol's max_tokens

static char *read_file(const char *path, size_t *len) {
    FILE *f = fopen(path, "rb");
    if (f == NULL) {
        return NULL;
    }
    char *data = NULL;
    size_t cap = 0;
    *len = 0;
    for (;;) {
        if (*len == cap) {
            cap = cap == 0 ? 1 << 16 : cap * 2;
            char *grown = realloc(data, cap + 1);
            if (grown == NULL) {
                free(data);
                fclose(f);
                return NULL;
            }
            data = grown;
        }
        const size_t n = fread(data + *len, 1, cap - *len, f);
        *len += n;
        if (n == 0) {
            break;
        }
    }
    const int failed = ferror(f);
    fclose(f);
    if (failed) {
        free(data);
        return NULL;
    }
    data[*len] = '\0';
    return data;
}

static void put_ids(FILE *out, const char *name, const int32_t *ids, int32_t n) {
    fprintf(out, ",\"%s\":[", name);
    for (int32_t i = 0; i < n; i++) {
        fprintf(out, i == 0 ? "%d" : ",%d", ids[i]);
    }
    fputc(']', out);
}

static void put_result(FILE *out, const char *key, const char *started_utc, const lm_result *r) {
    // Keys are dish ids and trial keys: letters, digits, '_' and '-', nothing to escape.
    fprintf(out, "{\"key\":\"%s\",\"started_utc\":\"%s\",\"stop_reason\":\"%s\"", key, started_utc,
            r->stop_reason);
    fprintf(out, ",\"prompt_tokens\":%d,\"output_tokens\":%d", r->prompt_tokens, r->output_tokens);
    fprintf(out, ",\"image_ms\":%.3f,\"prompt_ms\":%.3f,\"generate_ms\":%.3f", r->image_ms,
            r->prompt_ms, r->generate_ms);
    put_ids(out, "batch_pos_max", r->batch_pos_max, r->n_batches);
    put_ids(out, "prompt_ids", r->prompt_ids, r->prompt_tokens);
    put_ids(out, "output_ids", r->output_ids, r->output_tokens);
    fputs(",\"text_hex\":\"", out);
    for (size_t i = 0; i < r->text_len; i++) {
        fprintf(out, "%02x", (unsigned char)r->text[i]);
    }
    fputs("\"}\n", out);
    fflush(out);
}

int main(int argc, char **argv) {
    bool cpu_only = false;
    const char *log_path = NULL;
    int a = 1;
    for (; a < argc && strncmp(argv[a], "--", 2) == 0; a++) {
        if (strcmp(argv[a], "--cpu") == 0) {
            cpu_only = true;
        } else if (strcmp(argv[a], "--log") == 0 && a + 1 < argc) {
            log_path = argv[++a];
        } else {
            break;
        }
    }
    if (argc - a != 6) {
        fprintf(stderr,
                "usage: %s [--cpu] [--log FILE] MODEL MMPROJ BACKEND_DIR PROMPT_FILE CALLS_TSV "
                "OUT_JSONL\n",
                argv[0]);
        return 2;
    }
    argv += a - 1; // the positional arguments are argv[1] to argv[6] from here on
    size_t prompt_len = 0, calls_len = 0;
    char *prompt = read_file(argv[4], &prompt_len);
    char *calls = read_file(argv[5], &calls_len);
    if (prompt == NULL || calls == NULL) {
        fprintf(stderr, "could not read %s: expected a readable file\n",
                prompt == NULL ? argv[4] : argv[5]);
        return 2;
    }
    char err[1024] = "";
    const char *backend_dir = strcmp(argv[3], "-") == 0 ? NULL : argv[3];
    lm_model *m = lm_open(argv[1], argv[2], backend_dir, cpu_only, log_path, err, sizeof(err));
    if (m == NULL) {
        fprintf(stderr, "%s\n", err);
        return 2;
    }
    FILE *out = fopen(argv[6], "wb");
    if (out == NULL) {
        fprintf(stderr, "could not create %s: expected a writable path\n", argv[6]);
        lm_close(m);
        return 2;
    }
    int status = 0;
    char *save = NULL;
    for (char *line = strtok_r(calls, "\n", &save); line != NULL;
         line = strtok_r(NULL, "\n", &save)) {
        char *tab = strchr(line, '\t');
        if (tab == NULL) {
            fprintf(stderr, "expected KEY<tab>IMAGE_PATH, got the line %s\n", line);
            status = 2;
            break;
        }
        *tab = '\0';
        size_t image_len = 0;
        char *image = read_file(tab + 1, &image_len);
        if (image == NULL) {
            fprintf(stderr, "%s: could not read the image %s\n", line, tab + 1);
            status = 1;
            break;
        }
        char started_utc[32];
        const time_t now = time(NULL);
        struct tm tm;
        strftime(started_utc, sizeof(started_utc), "%Y-%m-%dT%H:%M:%S+00:00", gmtime_r(&now, &tm));
        lm_result r;
        const int rc = lm_run(m, (const uint8_t *)image, image_len, prompt, prompt_len, MAX_TOKENS,
                              &r, err, sizeof(err));
        free(image);
        if (rc != 0) {
            fprintf(stderr, "%s: %s\n", line, err);
            status = 1;
            break;
        }
        put_result(out, line, started_utc, &r);
        fprintf(stderr, "%s: %d prompt tokens, %d output tokens, %s, %.1f s\n", line,
                r.prompt_tokens, r.output_tokens, r.stop_reason,
                (r.prompt_ms + r.generate_ms) / 1000.0);
        lm_result_free(&r);
    }
    fclose(out);
    lm_close(m);
    free(prompt);
    free(calls);
    return status;
}
