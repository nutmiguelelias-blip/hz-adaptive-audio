# VIDA-Wave v1.0.0 — Freestanding C11 Kernel Build & 3-Gate Binary Audit Makefile
# SPDX-License-Identifier: Apache-2.0

SHELL := /bin/sh

ifeq ($(origin CC),default)
CC := gcc
endif

LD               ?= ld
NM               ?= nm
OBJDUMP          ?= objdump
VIDA_ENABLE_AVX2 ?= 1
STACK_LIMIT      ?= 512

IS_CLANG := $(shell printf '' | $(CC) -dM -E - 2>/dev/null | awk '$$2 == "__clang__" { f = 1 } END { print (f ? 1 : 0) }')

ifeq ($(IS_CLANG),1)
STACK_FLAGS      := -fstack-usage -Wframe-larger-than=$(STACK_LIMIT)
GCC_ONLY_NO_DIST :=
else
STACK_FLAGS      := -fstack-usage -Wstack-usage=$(STACK_LIMIT)
GCC_ONLY_NO_DIST := -fno-tree-loop-distribute-patterns
endif

STRICT_WARN := -Wall -Wextra -Werror -Wconversion -Wshadow

KERNEL_COMMON := -O2 -std=c11 -ffreestanding -fno-builtin $(STRICT_WARN) \
                 -mno-red-zone $(GCC_ONLY_NO_DIST) $(STACK_FLAGS) -MMD -MP -Iinclude

KERNEL_BASE_CFLAGS := $(KERNEL_COMMON) \
                      -mgeneral-regs-only -mno-sse -mno-sse2 -mno-mmx -mno-avx -mno-avx2 \
                      -mno-80387 -mno-fp-ret-in-387

ifeq ($(VIDA_ENABLE_AVX2),1)
KERNEL_AVX2_CFLAGS := $(KERNEL_COMMON) -mavx2 -DVIDA_ENABLE_AVX2=1
else
KERNEL_AVX2_CFLAGS := $(KERNEL_BASE_CFLAGS) -UVIDA_ENABLE_AVX2
endif

SAN_FLAGS := -O1 -g -fno-omit-frame-pointer -fsanitize=undefined,address -fno-sanitize-recover=all

SAN_BASE_CFLAGS := -std=c11 -ffreestanding -fno-builtin $(STRICT_WARN) \
                   -mgeneral-regs-only -mno-sse -mno-sse2 -mno-mmx -mno-avx -mno-avx2 \
                   -mno-80387 -mno-fp-ret-in-387 -mno-red-zone $(GCC_ONLY_NO_DIST) \
                   $(SAN_FLAGS) -MMD -MP -Iinclude

ifeq ($(VIDA_ENABLE_AVX2),1)
SAN_AVX2_CFLAGS := -std=c11 -ffreestanding -fno-builtin $(STRICT_WARN) \
                   -mavx2 -DVIDA_ENABLE_AVX2=1 -mno-red-zone $(GCC_ONLY_NO_DIST) \
                   $(SAN_FLAGS) -MMD -MP -Iinclude
else
SAN_AVX2_CFLAGS := $(SAN_BASE_CFLAGS) -UVIDA_ENABLE_AVX2
endif

UNIT_CFLAGS     := -O2 -g -std=c11 $(STRICT_WARN) -MMD -MP -Iinclude
UNIT_SAN_CFLAGS := -std=c11 $(STRICT_WARN) $(SAN_FLAGS) -DVIDA_SANITIZED -MMD -MP -Iinclude

KERNEL_BASE_OBJ   := build/kernel/vida_wave.o
KERNEL_AVX2_OBJ   := build/kernel/vida_wave_avx2.o
KERNEL_LINKED_OBJ := build/kernel/vida_wave_kernel.o

SAN_BASE_OBJ      := build/san/vida_wave.o
SAN_AVX2_OBJ      := build/san/vida_wave_avx2.o

UNIT_BIN          := build/unit/test_kernel_unit
UNIT_SAN_BIN      := build/san/test_kernel_unit

TOOLCHAIN_STAMP := build/kernel/.toolchain.stamp
TOOLCHAIN_SIG   := $(CC)|$(IS_CLANG)|$(VIDA_ENABLE_AVX2)|$(STACK_LIMIT)|$(KERNEL_BASE_CFLAGS)|$(KERNEL_AVX2_CFLAGS)

ifeq ($(filter clean,$(MAKECMDGOALS)),)
_STAMP_SYNC := $(shell mkdir -p build/kernel; sig='$(TOOLCHAIN_SIG)'; \
	if [ ! -f $(TOOLCHAIN_STAMP) ] || [ "$$(cat $(TOOLCHAIN_STAMP) 2>/dev/null)" != "$$sig" ]; then \
		printf '%s\n' "$$sig" > $(TOOLCHAIN_STAMP).tmp && mv $(TOOLCHAIN_STAMP).tmp $(TOOLCHAIN_STAMP); \
	fi)
endif

$(TOOLCHAIN_STAMP):
	@mkdir -p $(@D)
	@printf '%s\n' '$(TOOLCHAIN_SIG)' > $@.tmp && mv $@.tmp $@

# Shared POSIX awk program to enforce strictly 0 FPU/SIMD/x87 instructions
AWK_ZERO_SIMD := BEGIN { insns = 0; fails = 0 } \
/^[[:space:]]+[0-9a-fA-F]+:[[:space:]]+/ { \
	line = $$0; \
	sub(/^[[:space:]]+[0-9a-fA-F]+:[[:space:]]+/, "", line); \
	sub(/\#.*/, "", line); \
	gsub(/<[^>]*>/, "", line); \
	sub(/^[[:space:]]+/, "", line); \
	sub(/[[:space:]]+$$/, "", line); \
	if (line == "") next; \
	insns++; \
	n = split(line, tok, /[[:space:]]+/); \
	idx = 1; \
	while (idx <= n && (tok[idx] ~ /^(lock|rep|repz|repne|data16|cs|ds|es|fs|gs|ss|bnd|notrack)$$/ || tok[idx] ~ /^rex/)) idx++; \
	if (idx > n) next; \
	mn = tolower(tok[idx]); \
	ops = ""; \
	for (i = idx + 1; i <= n; i++) ops = ops " " tolower(tok[i]); \
	bad = 0; \
	if (ops ~ /%(xmm|ymm|zmm|mm[0-7]|k[0-7]|st(\([0-7]\))?)([^a-z0-9_]|$$)/) bad = 1; \
	if (mn ~ /^v/ && mn != "verr" && mn != "verw") bad = 1; \
	if (mn ~ /^f/) bad = 1; \
	if (mn ~ /^(emms|ldmxcsr|stmxcsr|movnt|maskmov|pmov|punpck|pack[su]s|padd|psub|pmul|pavg|pmax|pmin|psad|psll|psrl|psra|pand|por|pxor|pcmp|pextr|pinsr|pshuf|psign|pabs|palignr|phadd|phsub|pmadd|ptest|blend|dp[ps]d|extractps|insertps|round[ps][sd]|mpsadbw|movap|movup|movhl|movlh|movhp|movlp|movmsk|movss|movsd|movdq|movq2dq|movdq2q|add[ps][sd]|sub[ps][sd]|mul[ps][sd]|div[ps][sd]|sqrt[ps][sd]|rcp[ps]s|rsqrt[ps]s|max[ps][sd]|min[ps][sd]|andn?[ps][sd]|or[ps][sd]|xor[ps][sd]|cmp[ps][sd]|comis[sd]|ucomis[sd]|cvt|shuf[ps][sd]|unpck|hadd|hsub|addsub|lddqu|movshdup|movsldup|movddup|aes|pclmul|sha[12])/) bad = 1; \
	if (bad) { print "FAIL SIMD/FPU [" fname "]: " $$0 > "/dev/stderr"; fails++ } \
} \
END { \
	if (insns == 0) { print "FAIL SIMD/FPU [" fname "]: 0 instructions parsed (empty .text)" > "/dev/stderr"; exit 1 } \
	if (fails > 0) { print "FAIL SIMD/FPU [" fname "]: " fails " forbidden instructions in " insns " insns" > "/dev/stderr"; exit 1 } \
	print "OK   SIMD/FPU [" fname "]: 0 forbidden instructions across " insns " insns" \
}

.PHONY: all kernel-obj audit-kernel test-unit test-exp test bench ejemplo clean

all: kernel-obj audit-kernel test-unit

kernel-obj: $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) $(KERNEL_LINKED_OBJ)

$(KERNEL_BASE_OBJ): src/vida_wave.c include/vida_wave.h $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(KERNEL_BASE_CFLAGS) -c $< -o $@

$(KERNEL_AVX2_OBJ): src/vida_wave_avx2.c include/vida_wave.h $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(KERNEL_AVX2_CFLAGS) -c $< -o $@

$(KERNEL_LINKED_OBJ): $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ)
	@mkdir -p $(@D)
	$(LD) -r $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) -o $@

$(SAN_BASE_OBJ): src/vida_wave.c include/vida_wave.h $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(SAN_BASE_CFLAGS) -c $< -o $@

$(SAN_AVX2_OBJ): src/vida_wave_avx2.c include/vida_wave.h $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(SAN_AVX2_CFLAGS) -c $< -o $@

$(UNIT_BIN): tests/test_kernel_unit.c $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(UNIT_CFLAGS) tests/test_kernel_unit.c $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) -o $@

$(UNIT_SAN_BIN): tests/test_kernel_unit.c $(SAN_BASE_OBJ) $(SAN_AVX2_OBJ) $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	$(CC) $(UNIT_SAN_CFLAGS) tests/test_kernel_unit.c $(SAN_BASE_OBJ) $(SAN_AVX2_OBJ) -o $@

EJEMPLO_BIN       := build/unit/hola_vida

$(EJEMPLO_BIN): ejemplos/hola_vida.c $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) $(TOOLCHAIN_STAMP)
	@mkdir -p $(@D)
	@$(CC) $(UNIT_CFLAGS) ejemplos/hola_vida.c $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) -o $@

# Comprime, recupera y hace sonar la alarma en una pantalla.
ejemplo: $(EJEMPLO_BIN)
	@./$(EJEMPLO_BIN)

audit-kernel: kernel-obj
	@echo "=== VIDA-Wave Kernel 3-Gate Binary Audit (CC=$(CC), VIDA_ENABLE_AVX2=$(VIDA_ENABLE_AVX2), STACK_LIMIT=$(STACK_LIMIT)) ==="
	@# --- Gate 1: STRICT 0-line nm -u -P on ALL THREE kernel objects ---
	@$(NM) -u -P $(KERNEL_BASE_OBJ) > build/kernel/.nm_base.txt || exit 1
	@if [ -s build/kernel/.nm_base.txt ]; then \
		echo "FAIL Gate 1 [$(KERNEL_BASE_OBJ)]: unexpected undefined symbols:" >&2; \
		cat build/kernel/.nm_base.txt >&2; \
		exit 1; \
	fi
	@echo "OK   Gate 1 [$(KERNEL_BASE_OBJ)]: 0 undefined symbols"
	@$(NM) -u -P $(KERNEL_AVX2_OBJ) > build/kernel/.nm_avx2.txt || exit 1
	@if [ -s build/kernel/.nm_avx2.txt ]; then \
		echo "FAIL Gate 1 [$(KERNEL_AVX2_OBJ)]: unexpected undefined symbols:" >&2; \
		cat build/kernel/.nm_avx2.txt >&2; \
		exit 1; \
	fi
	@echo "OK   Gate 1 [$(KERNEL_AVX2_OBJ)]: 0 undefined symbols"
	@$(NM) -u -P $(KERNEL_LINKED_OBJ) > build/kernel/.nm_kernel.txt || exit 1
	@if [ -s build/kernel/.nm_kernel.txt ]; then \
		echo "FAIL Gate 1 [$(KERNEL_LINKED_OBJ)]: unexpected undefined symbols:" >&2; \
		cat build/kernel/.nm_kernel.txt >&2; \
		exit 1; \
	fi
	@echo "OK   Gate 1 [$(KERNEL_LINKED_OBJ)]: 0 undefined symbols"
	@# --- Gate 2a: Strictly 0 FPU/SIMD/x87 in vida_wave.o ---
	@$(OBJDUMP) -d --no-show-raw-insn $(KERNEL_BASE_OBJ) > build/kernel/.vida_wave.dis || exit 1
	@awk -v fname="$(KERNEL_BASE_OBJ)" '$(AWK_ZERO_SIMD)' build/kernel/.vida_wave.dis || exit 1
	@# --- Gate 2b: AVX2 object codegen & wrapper guard verification ---
	@$(OBJDUMP) -d --no-show-raw-insn $(KERNEL_AVX2_OBJ) > build/kernel/.vida_wave_avx2.dis || exit 1
	@if [ "$(VIDA_ENABLE_AVX2)" = "1" ]; then \
		awk ' \
		BEGIN { insns=0; ymm=0; vpmullw=0; vpxor=0; vzeroupper=0; cur=""; w_bad=0; w_seen=0 } \
		/^[0-9a-fA-F]+[[:space:]]+<[^>]+>:/ { \
			cur = $$2; sub(/^</, "", cur); sub(/>:$$/, "", cur); \
			if (cur == "vida_f16_fwd_batch_avx2" || cur == "vida_f16_inv_batch_avx2") w_seen++; \
			next \
		} \
		/^[[:space:]]+[0-9a-fA-F]+:[[:space:]]+/ { \
			line = $$0; \
			sub(/^[[:space:]]+[0-9a-fA-F]+:[[:space:]]+/, "", line); \
			sub(/#.*/, "", line); gsub(/<[^>]*>/, "", line); \
			sub(/^[[:space:]]+/, "", line); sub(/[[:space:]]+$$/, "", line); \
			if (line == "") next; \
			insns++; \
			l = tolower(line); \
			if (l ~ /%ymm[0-9]/) ymm++; \
			if (l ~ /(^|[[:space:]])vpmullw([[:space:]]|$$)/) vpmullw++; \
			if (l ~ /(^|[[:space:]])vpxor([[:space:]]|$$)/) vpxor++; \
			if (l ~ /(^|[[:space:]])vzeroupper([[:space:]]|$$)/) vzeroupper++; \
			if (cur == "vida_f16_fwd_batch_avx2" || cur == "vida_f16_inv_batch_avx2") { \
				n = split(l, tok, /[[:space:]]+/); \
				idx = 1; \
				while (idx <= n && (tok[idx] ~ /^(lock|rep|repz|repne|data16|bnd|notrack)$$/ || tok[idx] ~ /^rex/)) idx++; \
				mn = (idx <= n) ? tok[idx] : ""; \
				if (l ~ /%(xmm|ymm|zmm)/ || (mn ~ /^v/ && mn != "verr" && mn != "verw")) { \
					print "FAIL Gate 2b [wrapper " cur "]: SIMD before guard: " $$0 > "/dev/stderr"; \
					w_bad++; \
				} \
			} \
		} \
		END { \
			if (insns == 0 || ymm < 1 || vpmullw < 1 || vpxor < 1 || vzeroupper < 1 || w_seen != 2 || w_bad > 0) { \
				print "FAIL Gate 2b [$(KERNEL_AVX2_OBJ)]: insns=" insns " ymm=" ymm " vpmullw=" vpmullw " vpxor=" vpxor " vzeroupper=" vzeroupper " wrappers=" w_seen " wrapper_simd=" w_bad > "/dev/stderr"; \
				exit 1; \
			} \
			print "OK   Gate 2b [$(KERNEL_AVX2_OBJ)]: insns=" insns " ymm=" ymm " vpmullw=" vpmullw " vpxor=" vpxor " vzeroupper=" vzeroupper " wrapper_simd=0"; \
		}' build/kernel/.vida_wave_avx2.dis || exit 1; \
	else \
		awk -v fname="$(KERNEL_AVX2_OBJ)" '$(AWK_ZERO_SIMD)' build/kernel/.vida_wave_avx2.dis || exit 1; \
	fi
	@# --- Gate 3: Static stack usage <= STACK_LIMIT on BOTH .su files ---
	@test -s build/kernel/vida_wave.su && test -s build/kernel/vida_wave_avx2.su || { \
		echo "FAIL Gate 3: missing or empty .su stack usage files" >&2; exit 1; \
	}
	@for f in build/kernel/vida_wave.su build/kernel/vida_wave_avx2.su; do \
		awk -F '\t' -v lim="$(STACK_LIMIT)" -v fn="$$f" ' \
		BEGIN { n = 0; maxb = 0; bad = 0 } \
		{ \
			n++; \
			if (NF != 3 || $$2 !~ /^[0-9]+$$/ || ($$2 + 0) > lim || $$3 != "static") { \
				print "FAIL Gate 3 [" fn "]: " $$0 > "/dev/stderr"; \
				bad++; \
			} else if (($$2 + 0) > maxb) { \
				maxb = $$2 + 0; \
			} \
		} \
		END { \
			if (n == 0 || bad > 0) { \
				print "FAIL Gate 3 [" fn "]: n=" n " violations=" bad > "/dev/stderr"; \
				exit 1; \
			} \
			print "OK   Gate 3 [" fn "]: " n " funcs, max=" maxb "/" lim " B static"; \
		}' "$$f" || exit 1; \
	done
	@echo "=== ALL 3 KERNEL AUDIT GATES PASSED ==="

test-unit: $(UNIT_BIN) $(UNIT_SAN_BIN)
	@echo "=== Running Release Unit Tests ($(UNIT_BIN)) ==="
	./$(UNIT_BIN)
	@echo "=== Running ASan+UBSan Unit Tests ($(UNIT_SAN_BIN)) ==="
	./$(UNIT_SAN_BIN)

# --- Fase 4: batería experimental (Tests 1-4 y 6) bajo ASan+UBSan ---
EXP_INC      := -D_POSIX_C_SOURCE=200809L -Itests -Itests/e2e
SUITE_BIN    := build/san/test_vidawave_suite
MUTANT_SRC   := build/mutante/vida_wave_mutada.c
MUTANT_BIN   := build/san/test_bist_mutante
BENCH_BIN    := build/bin/bench_vidawave
EXP_HDRS     := tests/vida_exp_common.h tests/e2e/e2e_common.h include/vida_wave.h

# Copia del núcleo con ganchos de falla en su aritmética real (Test 4).
$(MUTANT_SRC): src/vida_wave.c scripts/mutar_nucleo.py
	python3 scripts/mutar_nucleo.py $< $@

$(SUITE_BIN): tests/test_vidawave_suite.c $(EXP_HDRS) $(SAN_BASE_OBJ) $(SAN_AVX2_OBJ)
	@mkdir -p $(@D)
	$(CC) $(UNIT_SAN_CFLAGS) $(EXP_INC) $< $(SAN_BASE_OBJ) $(SAN_AVX2_OBJ) -lm -o $@

$(MUTANT_BIN): tests/test_bist_mutante.c $(EXP_HDRS) $(MUTANT_SRC) $(SAN_AVX2_OBJ)
	@mkdir -p $(@D)
	$(CC) $(UNIT_SAN_CFLAGS) $(EXP_INC) $< $(MUTANT_SRC) $(SAN_AVX2_OBJ) -lm -o $@

test-exp: $(SUITE_BIN) $(MUTANT_BIN)
	./$(SUITE_BIN)
	./$(MUTANT_BIN)

test: test-unit test-exp

# --- Fase 4: Test 5. Depende de kernel-obj: `make clean && make bench` basta ---
$(BENCH_BIN): bench/bench_vidawave.c $(EXP_HDRS) $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ)
	@mkdir -p $(@D)
	$(CC) -O2 -std=c11 $(STRICT_WARN) $(EXP_INC) -Iinclude $< $(KERNEL_BASE_OBJ) $(KERNEL_AVX2_OBJ) -lm -o $@

bench: kernel-obj $(BENCH_BIN)
	./$(BENCH_BIN)

clean:
	rm -rf build

-include $(wildcard build/kernel/*.d build/san/*.d build/unit/*.d)
