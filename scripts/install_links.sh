#!/usr/bin/env bash
set -euo pipefail

# Idempotent multi-harness installer & verifier for staining-workflow
# Harnesses:
#   antigravity : ~/.gemini/config/plugins/staining-workflow/ (+ optional ~/.agents/skills/fiji-skill)
#   codex       : ~/.codex/skills/staining-analysis-presentation (+ optional delimited block in ~/.codex/AGENTS.md)
#   claude      : ~/.claude/skills/staining-analysis-presentation (+ optional ~/.claude/skills/fiji-skill)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PLUGIN_SRC="${REPO_ROOT}/plugin"

PLUGIN_DST="${HOME}/.gemini/config/plugins/staining-workflow"
FIJI_SRC="${HOME}/.codex/skills/fiji-skill"

AGY_FIJI_LINK="${HOME}/.agents/skills/fiji-skill"
AGY_DUPLICATE_GUARD="${HOME}/.agents/skills/staining-analysis-presentation"
CODEX_SKILL_LINK="${HOME}/.codex/skills/staining-analysis-presentation"
CLAUDE_SKILL_LINK="${HOME}/.claude/skills/staining-analysis-presentation"
CLAUDE_FIJI_LINK="${HOME}/.claude/skills/fiji-skill"
CODEX_AGENTS_MD="${HOME}/.codex/AGENTS.md"
CODEX_AGENTS_BAK="${HOME}/.codex/AGENTS.md.bak-staining-workflow"

MODE="install"
TARGET="all"
EDIT_CODEX_AGENTS_MD=1

usage() {
  cat <<'EOF'
Usage: bash scripts/install_links.sh [OPTIONS]

Options:
  --target <spec>       Target harness(es): auto | all | antigravity | codex | claude
                        (comma-separated allowed, e.g. antigravity,codex; default: all)
  --no-codex-agents-md  Do not append the coordination rule block to ~/.codex/AGENTS.md
  --dry-run             Preview planned operations without modifying files
  --verify              Verify installed plugin files, symlinks, dedup guard, and rules
  -h, --help            Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) MODE="dry-run"; shift ;;
    --verify)  MODE="verify"; shift ;;
    --no-codex-agents-md) EDIT_CODEX_AGENTS_MD=0; shift ;;
    --target)
      [[ $# -ge 2 ]] || { echo "Missing value for --target" >&2; exit 1; }
      TARGET="$2"; shift 2 ;;
    --target=*)
      TARGET="${1#*=}"; shift ;;
    --help|-h)
      usage; exit 0 ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1 ;;
  esac
done

DO_AGY=0
DO_CODEX=0
DO_CLAUDE=0

if [[ "$TARGET" == "auto" ]]; then
  [[ -d "${HOME}/.gemini" ]] && DO_AGY=1
  [[ -d "${HOME}/.codex" ]] && DO_CODEX=1
  [[ -d "${HOME}/.claude" ]] && DO_CLAUDE=1
  if [[ "$DO_AGY" -eq 0 && "$DO_CODEX" -eq 0 && "$DO_CLAUDE" -eq 0 ]]; then
    DO_AGY=1
  fi
elif [[ "$TARGET" == "all" ]]; then
  DO_AGY=1; DO_CODEX=1; DO_CLAUDE=1
else
  IFS=',' read -ra PARTS <<< "$TARGET"
  for part in "${PARTS[@]}"; do
    case "$part" in
      antigravity) DO_AGY=1 ;;
      codex)       DO_CODEX=1 ;;
      claude)      DO_CLAUDE=1 ;;
      *)
        echo "Unknown target: $part (expected auto|all|antigravity|codex|claude)" >&2
        exit 1 ;;
    esac
  done
fi

if [[ "$DO_AGY" -eq 1 ]]; then
  SKILL_CANONICAL="${PLUGIN_DST}/skills/staining-analysis-presentation"
else
  SKILL_CANONICAL="${PLUGIN_SRC}/skills/staining-analysis-presentation"
fi

CODEX_BLOCK=$(cat <<'EOF'
<!-- STAINING-WORKFLOW:START -->
## 染色分析与顶刊展示协作约定（QuPath / Fiji ⇄ Staining Presentation）
- 使用 `$fiji-skill` 或 `$qupath-pathology` 导出供后续统计/论文拼图的数据时，优先随手导出：`bio_replicate_id`（动物/患者/切片编号，防单细胞假重复）、总组织面积分母列（供双指标归一化）、物理像素比例尺 `um_per_px` / `mm_per_px`，以及组间统一锁定 LUT 的 **8-bit RGB** 代表图（PNG/RGB TIFF）。
- 使用 `$staining-analysis-presentation` 统计、绘图或拼图前，先跑 `python3 scripts/validate_inputs.py --manifest <manifest> --out-dir <out>`：
  - 若退出码为 `2`（`NEEDS_BACKFILL`），先暂停出图，读取 `backfill_tickets.json`，按 `target_skill` 回呼 `$qupath-pathology`、`$fiji-skill`（严格遵守 Fiji 修改前先提方案等待用户批准）或向用户补充实验元数据；补齐后重新预检至 `READY` 再继续 `run_stats.py` → `plot_stats.py` → `compose_figure.py` → `generate_captions.py`。
  - 严禁在 Python 中对原始 16-bit/多通道荧光 TIFF 单独做 auto-contrast、严禁编造无校准标尺、严禁对 Form 4 定性解卷积图硬凑统计检验、严禁把单细胞/多视野当作独立生物学重复做检验。
<!-- STAINING-WORKFLOW:END -->
EOF
)

if [[ "$MODE" == "dry-run" ]]; then
  echo "[DRY-RUN] Targets resolved: antigravity=${DO_AGY} codex=${DO_CODEX} claude=${DO_CLAUDE}"
  if [[ "$DO_AGY" -eq 1 ]]; then
    echo "[DRY-RUN] Would sync plugin: ${PLUGIN_SRC} -> ${PLUGIN_DST}"
    echo "[DRY-RUN] Would enforce NO:  ${AGY_DUPLICATE_GUARD} (prevent Antigravity duplicate discovery)"
    if [[ -d "${FIJI_SRC}" ]]; then
      echo "[DRY-RUN] Would symlink:     ${AGY_FIJI_LINK} -> ${FIJI_SRC}"
    else
      echo "[DRY-RUN] Would skip optional fiji-skill symlink (${FIJI_SRC} not present)"
    fi
  fi
  if [[ "$DO_CODEX" -eq 1 ]]; then
    echo "[DRY-RUN] Would symlink:     ${CODEX_SKILL_LINK} -> ${SKILL_CANONICAL}"
    if [[ "$EDIT_CODEX_AGENTS_MD" -eq 1 ]]; then
      echo "[DRY-RUN] Would upsert delimited STAINING-WORKFLOW block in: ${CODEX_AGENTS_MD} (backup: ${CODEX_AGENTS_BAK})"
    else
      echo "[DRY-RUN] Would skip editing ${CODEX_AGENTS_MD} (--no-codex-agents-md)"
    fi
  fi
  if [[ "$DO_CLAUDE" -eq 1 ]]; then
    echo "[DRY-RUN] Would symlink:     ${CLAUDE_SKILL_LINK} -> ${SKILL_CANONICAL}"
    if [[ -d "${FIJI_SRC}" ]]; then
      echo "[DRY-RUN] Would symlink:     ${CLAUDE_FIJI_LINK} -> ${FIJI_SRC}"
    else
      echo "[DRY-RUN] Would skip optional fiji-skill symlink (${FIJI_SRC} not present)"
    fi
  fi
  exit 0
fi

if [[ "$MODE" == "verify" ]]; then
  FAIL=0
  check_file() {
    if [[ -e "$1" ]]; then
      echo "OK   file: $1"
    else
      echo "FAIL missing: $1" >&2
      FAIL=1
    fi
  }
  check_link() {
    local link="$1"
    local expected="$2"
    if [[ -L "$link" ]]; then
      local actual
      actual="$(readlink "$link")"
      if [[ "$actual" == "$expected" && -e "$link" ]]; then
        echo "OK   symlink: $link -> $actual"
      else
        echo "FAIL symlink mismatch/dangling: $link -> $actual (expected $expected)" >&2
        FAIL=1
      fi
    else
      echo "FAIL not a symlink: $link" >&2
      FAIL=1
    fi
  }

  if [[ "$DO_AGY" -eq 1 ]]; then
    check_file "${PLUGIN_DST}/plugin.json"
    check_file "${PLUGIN_DST}/rules/AGENTS.md"
    check_file "${SKILL_CANONICAL}/SKILL.md"
    python3 -c "import json; d=json.load(open('${PLUGIN_DST}/plugin.json')); assert d['name']=='staining-workflow'; print('OK   plugin.json parses cleanly (name=' + d['name'] + ')')"

    if [[ -e "${AGY_DUPLICATE_GUARD}" || -L "${AGY_DUPLICATE_GUARD}" ]]; then
      echo "FAIL duplicate skill detected in ~/.agents/skills/: ${AGY_DUPLICATE_GUARD}" >&2
      FAIL=1
    else
      echo "OK   dedup: ${AGY_DUPLICATE_GUARD} absent (no Antigravity duplicate discovery)"
    fi

    if [[ -d "${FIJI_SRC}" ]]; then
      check_link "${AGY_FIJI_LINK}" "${FIJI_SRC}"
    else
      echo "SKIP optional upstream fiji-skill not found at ${FIJI_SRC}"
    fi
  fi

  if [[ "$DO_CODEX" -eq 1 ]]; then
    check_link "${CODEX_SKILL_LINK}" "${SKILL_CANONICAL}"
    if [[ "$EDIT_CODEX_AGENTS_MD" -eq 1 ]]; then
      if [[ -f "${CODEX_AGENTS_MD}" ]] && grep -q "<!-- STAINING-WORKFLOW:START -->" "${CODEX_AGENTS_MD}" && grep -q "<!-- STAINING-WORKFLOW:END -->" "${CODEX_AGENTS_MD}"; then
        echo "OK   codex rule block present in ${CODEX_AGENTS_MD}"
      else
        echo "FAIL codex rule block missing in ${CODEX_AGENTS_MD}" >&2
        FAIL=1
      fi
    fi
  fi

  if [[ "$DO_CLAUDE" -eq 1 ]]; then
    check_link "${CLAUDE_SKILL_LINK}" "${SKILL_CANONICAL}"
    if [[ -d "${FIJI_SRC}" ]]; then
      check_link "${CLAUDE_FIJI_LINK}" "${FIJI_SRC}"
    else
      echo "SKIP optional upstream fiji-skill not found at ${FIJI_SRC}"
    fi
  fi

  exit "$FAIL"
fi

# --- INSTALL MODE ---
# 1. Verify source exists before touching any destination
if [[ ! -d "${PLUGIN_SRC}" || ! -f "${PLUGIN_SRC}/plugin.json" ]]; then
  echo "FAIL plugin source missing or invalid: ${PLUGIN_SRC}" >&2
  exit 1
fi

if [[ "$DO_AGY" -eq 1 ]]; then
  mkdir -p "${HOME}/.gemini/config/plugins" "${HOME}/.agents/skills"
  rm -rf "${PLUGIN_DST}"
  cp -R "${PLUGIN_SRC}" "${PLUGIN_DST}"
  python3 -c "import json; d=json.load(open('${PLUGIN_DST}/plugin.json')); assert d['name']=='staining-workflow'"

  # Enforce Antigravity deduplication (never keep duplicate staining-analysis-presentation in ~/.agents/skills)
  if [[ -L "${AGY_DUPLICATE_GUARD}" ]]; then
    rm -f "${AGY_DUPLICATE_GUARD}"
  fi

  if [[ -d "${FIJI_SRC}" ]]; then
    ln -sfn "${FIJI_SRC}" "${AGY_FIJI_LINK}"
  fi
fi

if [[ "$DO_CODEX" -eq 1 ]]; then
  mkdir -p "${HOME}/.codex/skills"
  ln -sfn "${SKILL_CANONICAL}" "${CODEX_SKILL_LINK}"

  if [[ "$EDIT_CODEX_AGENTS_MD" -eq 1 ]]; then
    if [[ -f "${CODEX_AGENTS_MD}" && ! -f "${CODEX_AGENTS_BAK}" ]]; then
      cp "${CODEX_AGENTS_MD}" "${CODEX_AGENTS_BAK}"
    fi
    touch "${CODEX_AGENTS_MD}"
    CODEX_BLOCK="${CODEX_BLOCK}" python3 - "${CODEX_AGENTS_MD}" <<'PYEOF'
import os, re, sys
from pathlib import Path

target = Path(sys.argv[1])
block = os.environ["CODEX_BLOCK"].strip() + "\n"
text = target.read_text(encoding="utf-8")
pattern = re.compile(r"<!-- STAINING-WORKFLOW:START -->.*?<!-- STAINING-WORKFLOW:END -->\n?", re.DOTALL)
if pattern.search(text):
    new_text = pattern.sub(lambda _m: block, text)
else:
    sep = "" if (not text or text.endswith("\n\n")) else ("\n" if text.endswith("\n") else "\n\n")
    new_text = text + sep + block
target.write_text(new_text, encoding="utf-8")
PYEOF
  fi
fi

if [[ "$DO_CLAUDE" -eq 1 ]]; then
  mkdir -p "${HOME}/.claude/skills"
  ln -sfn "${SKILL_CANONICAL}" "${CLAUDE_SKILL_LINK}"
  if [[ -d "${FIJI_SRC}" ]]; then
    ln -sfn "${FIJI_SRC}" "${CLAUDE_FIJI_LINK}"
  fi
fi

echo "Installed staining-workflow (antigravity=${DO_AGY}, codex=${DO_CODEX}, claude=${DO_CLAUDE})."
