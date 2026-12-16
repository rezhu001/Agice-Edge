// Short synchronous text-only demo for the Rockchip v1.3.1 C API.
#include <stdio.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
#include "rkllm_c.h"

static bool failed;
static int receive(RKLLMResult *result, void *data, LLMCallState state) {
    (void)data;
    if (state == RKLLM_RUN_ERROR) {
        failed = true;
        fputs("RKLLM inference error\n", stderr);
    } else if (state == RKLLM_RUN_NORMAL && result && result->text) {
        fputs(result->text, stdout);
        fflush(stdout);
    } else if (state == RKLLM_RUN_FINISH && result) {
        RKLLMPerfStat perf = result->perf;
        fprintf(stderr, "prefill=%d tokens %.1fms, output=%d tokens %.1fms, VmHWM=%.1fMB\n",
                perf.prefill_tokens, perf.prefill_time_ms, perf.generate_tokens,
                perf.generate_time_ms, perf.memory_usage_mb);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 2 || argc > 3) {
        fputs("Usage: ./rkllm_cli /path/model.rkllm [prompt]\n", stderr);
        return 2;
    }
    char buf[4096];
    const char *prompt = argc == 3 ? argv[2] : fgets(buf, sizeof buf, stdin);
    if (!prompt || !*prompt || strlen(prompt) >= sizeof buf - 1) {
        fputs("Please provide one short prompt (up to 4094 bytes).\n", stderr);
        return 2;
    }
    RKLLMParam opts = rkllm_createDefaultParam();
    opts.model_path = argv[1];
    opts.max_context_len = 4096;
    opts.max_new_tokens = 96;
    opts.top_k = 1;
    opts.is_async = false;
    opts.skip_special_token = true;
    LLMHandle model = NULL;
    RKLLMCallback cb = {.result_callback = receive};
    int rc = rkllm_init(&model, &opts, &cb);
    if (rc) {
        fprintf(stderr, "rkllm_init failed %d\n", rc);
        return 1;
    }
    RKLLMInput input = {
        .role = "user", .enable_thinking = false,
        .input_type = RKLLM_INPUT_PROMPT, .prompt_input = prompt
    };
    RKLLMInferParam infer = {.mode = RKLLM_INFER_GENERATE};
    rc = rkllm_run(model, &input, &infer, NULL);
    putchar('\n');
    if (rc) fprintf(stderr, "rkllm_run failed %d\n", rc);
    int destroy_rc = rkllm_destroy(model);
    return failed || rc || destroy_rc ? 1 : 0;
}
