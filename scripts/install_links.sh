#!/usr/bin/env bash
set -euo pipefail

# Idempotent tri-harness installer & verifier for staining-workflow
# Harnesses: Antigravity (~/.gemini/config/plugins/ + ~/.agents/skills/),
#            Codex (~/.codex/skills/ + ~/.codex/AGENTS.md),
#            Claude Code (~/.claude/skills/).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PLUGIN_SRC="${REPO_ROOT}/plugin"

PLUGIN_DST="${HOME}/.gemini/config/plugins/staining-workflow"
SKILL_CANONICAL="${PLUGIN_DST}/skills/staining-analysis-presentation"
FIJI_SRC="${HOME}/.codex/skills/fiji-skill"

AGY_FIJI_LINK="${HOME}/.agents/skills/fiji-skill"
AGY_DUPLICATE_GUARD="${HOME}/.agents/skills/staining-analysis-presentation"
CODEX_SKILL_LINK="${HOME}/.codex/skills/staining-analysis-presentation"
CLAUDE_SKILL_LINK="${HOME}/.claude/skills/staining-analysis-presentation"
CLAUDE_FIJI_LINK="${HOME}/.claude/skills/fiji-skill"
CODEX_AGENTS_MD="${HOME}/.codex/AGENTS.md"
CODEX_AGENTS_BAK="${HOME}/.codex/AGENTS.md.bak-staining-workflow"

MODE="install"
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE="dry-run" ;;
    --verify)  MODE="verify" ;;
    --help|-h)
      echo "Usage: bash scripts/install_links.sh [--dry-run | --verify]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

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
  echo "[DRY-RUN] Would sync plugin: ${PLUGIN_SRC} -> ${PLUGIN_DST}"
  echo "[DRY-RUN] Would symlink:     ${AGY_FIJI_LINK} -> ${FIJI_SRC}"
  echo "[DRY-RUN] Would enforce NO:  ${AGY_DUPLICATE_GUARD} (prevent Antigravity duplicate discovery)"
  echo "[DRY-RUN] Would symlink:     ${CODEX_SKILL_LINK} -> ${SKILL_CANONICAL}"
  echo "[DRY-RUN] Would symlink:     ${CLAUDE_SKILL_LINK} -> ${SKILL_CANONICAL}"
  echo "[DRY-RUN] Would symlink:     ${CLAUDE_FIJI_LINK} -> ${FIJI_SRC}"
  echo "[DRY-RUN] Would upsert delimited STAINING-WORKFLOW block in: ${CODEX_AGENTS_MD} (backup: ${CODEX_AGENTS_BAK})"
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

  check_link "${AGY_FIJI_LINK}" "${FIJI_SRC}"
  check_link "${CODEX_SKILL_LINK}" "${SKILL_CANONICAL}"
  check_link "${CLAUDE_SKILL_LINK}" "${SKILL_CANONICAL}"
  check_link "${CLAUDE_FIJI_LINK}" "${FIJI_SRC}"

  if grep -q "<!-- STAINING-WORKFLOW:START -->" "${CODEX_AGENTS_MD}" && grep -q "<!-- STAINING-WORKFLOW:END -->" "${CODEX_AGENTS_MD}"; then
    echo "OK   codex rule block present in ${CODEX_AGENTS_MD}"
  else
    echo "FAIL codex rule block missing in ${CODEX_AGENTS_MD}" >&2
    FAIL=1
  fi

  exit "$FAIL"
fi

# --- INSTALL MODE ---
mkdir -p "${HOME}/.gemini/config/plugins" "${HOME}/.agents/skills" "${HOME}/.codex/skills" "${HOME}/.claude/skills"

# 1. Verify source exists before touching destination, then sync plugin directory cleanly
if [[ ! -d "${PLUGIN_SRC}" || ! -f "${PLUGIN_SRC}/plugin.json" ]]; then
  echo "FAIL plugin source missing or invalid: ${PLUGIN_SRC}" >&2
  exit 1
fi
rm -rf "${PLUGIN_DST}"
cp -R "${PLUGIN_SRC}" "${PLUGIN_DST}"
python3 -c "import json; d=json.load(open('${PLUGIN_DST}/plugin.json')); assert d['name']=='staining-workflow'"

# 2. Enforce Antigravity deduplication (never keep duplicate staining-analysis-presentation in ~/.agents/skills)
if [[ -L "${AGY_DUPLICATE_GUARD}" ]]; then
  rm -f "${AGY_DUPLICATE_GUARD}"
fi

# 3. Symlink fiji-skill into Antigravity & Claude Code (without copying source)
if [[ -d "${FIJI_SRC}" ]]; then
  ln -sfn "${FIJI_SRC}" "${AGY_FIJI_LINK}"
  ln -sfn "${FIJI_SRC}" "${CLAUDE_FIJI_LINK}"
else
  echo "WARN ${FIJI_SRC} not found; skipping fiji-skill symlinks" >&2
fi

# 4. Symlink staining-analysis-presentation into Codex & Claude Code
ln -sfn "${SKILL_CANONICAL}" "${CODEX_SKILL_LINK}"
ln -sfn "${SKILL_CANONICAL}" "${CLAUDE_SKILL_LINK}"

# 5. Idempotently upsert delimited collaboration block into ~/.codex/AGENTS.md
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

echo "Installed staining-workflow across Antigravity, Codex, and Claude Code."
