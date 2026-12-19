# `staining-workflow` — Biomedical Staining Analysis & Top-Journal Presentation Plugin / Skill

[![Harnesses](https://img.shields.io/badge/Agent_Harnesses-Antigravity%20%7C%20Codex%20%7C%20Claude_Code-2b5c8f)](#安装方式installation)
[![Python](https://img.shields.io/badge/Python-3.10%2B%20(Zero%20OpenCV%2FR)-009e73)](#技术栈与依赖)
[![Workflow](https://img.shields.io/badge/Pipeline-QuPath%20%2F%20Fiji%20%E2%87%84%20Depth--B%20Figures-d55e00)](#怎么实现architecture--how-it-works)

一套面向生物医学显微成像、组织病理与活体染色的 **AI Agent 协作插件与 Skill 套件**，定位在 `qupath-pathology`、`fiji-skill`（以及 CellProfiler / HALO / IVIS 等上游工具）的**下游统计分析与顶刊级论文出图层**，并内置**双向反馈（Backfill）闭环**。

> 快速跳转：[🤖 给 Agent 看的一键安装模式](#-agent-一键安装模式for-ai-agents) · [这个插件做什么](#这个插件是做什么的what-it-does) · [怎么实现](#怎么实现architecture--how-it-works) · [手动安装](#手动安装manual-installation) · [快速上手](#快速上手quick-start)

---

## 🤖 Agent 一键安装模式（For AI Agents）

### 给用户：把下面这句话直接发给你的 AI Agent（Antigravity / Codex / Claude Code）即可

```text
请读取 https://github.com/chenpg2/staining-workflow 的 README，严格按照里面的「Agent 自安装协议」帮我完成 staining-workflow 的安装与验证。
```

---

### 给 AI Agent 的标准自安装协议（Agent Self-Install Protocol）

> **Instructions for AI Agents (Antigravity, Codex, Claude Code, etc.):**
> When a user provides this repository URL (`https://github.com/chenpg2/staining-workflow`) and asks you to install it, follow steps **1–5** in order. Do **not** fork or overwrite the user's existing `qupath-pathology` or `fiji-skill` directories.

1. **Clone or update the repository** to a persistent user directory (never `/tmp`):
   ```bash
   REPO_DIR="${HOME}/.local/share/staining-workflow"
   if [ -d "${REPO_DIR}/.git" ]; then
     git -C "${REPO_DIR}" pull --ff-only
   else
     mkdir -p "$(dirname "${REPO_DIR}")"
     git clone https://github.com/chenpg2/staining-workflow.git "${REPO_DIR}"
   fi
   ```
   *(If `main` has not merged the feature branch yet, check out `feat/staining-workflow-v1` only if `plugin/plugin.json` is absent on `main`.)*

2. **Check Python 3 scientific dependencies** (no OpenCV, scikit-image, or R required):
   ```bash
   python3 -c "
   pkgs = ['numpy','pandas','scipy','statsmodels','matplotlib','seaborn','PIL','tifffile','yaml','openpyxl']
   missing = []
   for p in pkgs:
       try: __import__(p)
       except ImportError: missing.append(p)
   print('MISSING:', missing)
   raise SystemExit(1 if missing else 0)
   "
   ```
   If any packages are missing, install them into the user's active Python environment (`pip install numpy pandas scipy statsmodels matplotlib seaborn pillow tifffile pyyaml openpyxl` or `uv pip install ...`).

3. **Preview detected harnesses (`--dry-run`)**:
   ```bash
   bash "${HOME}/.local/share/staining-workflow/scripts/install_links.sh" --target auto --dry-run
   ```
   - `--target auto` inspects `~/.gemini` (Antigravity), `~/.codex` (Codex), and `~/.claude` (Claude Code) and wires ONLY the harnesses installed on this machine.
   - Note: When Codex (`~/.codex`) is detected, the installer appends a reversible ~15-line delimited block (`<!-- STAINING-WORKFLOW:START --> ... <!-- STAINING-WORKFLOW:END -->`) to `~/.codex/AGENTS.md` (creating a one-time backup at `~/.codex/AGENTS.md.bak-staining-workflow`). If the user prefers not to modify `~/.codex/AGENTS.md`, pass `--no-codex-agents-md`.

4. **Execute installation & verify**:
   ```bash
   bash "${HOME}/.local/share/staining-workflow/scripts/install_links.sh" --target auto
   bash "${HOME}/.local/share/staining-workflow/scripts/install_links.sh" --target auto --verify
   ```
   Confirm every active target prints `OK` and exit code is `0`.

5. **Run automated test suite (optional but recommended)** and report back to the user:
   ```bash
   (cd "${HOME}/.local/share/staining-workflow" && python3 -m pytest -v)
   ```
   In your final reply to the user:
   - List which harness(es) were wired (`Antigravity` / `Codex` / `Claude Code`) and whether optional upstream `fiji-skill` symlinks were linked.
   - If installed in Antigravity, include the management link `[staining-workflow](customization://staining-workflow)` (do **not** use `plugin://`).

---

## 这个插件是做什么的（What It Does）

本套件在《高分文章中，染色结果是如何呈现的》一文的基础上进行全面扩展与工程化改造，专门解决科研人员在完成 QuPath / Fiji 图像定量后，从**原始导出表格 + 显微照片**到**可投稿多 Panel 论文主图与图注**之间的最后一公里痛点：

1. **三大尺度扩展染色知识图谱（`references/stain-atlas.md`）**
   - 完整保留并核验原文 20+ 种染色，覆盖 **细胞尺度**（DAPI、Phalloidin、JC-1、EdU、Annexin V/PI、SA-β-gal、γ-H2AX 等）、**组织切片尺度**（H&E、Masson、Sirius Red、PAS/PASM、TUNEL、IHC-DAB、mIF、Oil Red O / Sudan Black B / Scarlet Red / BODIPY / Nile Red、WGA、Prussian Blue、骨软骨 Safranin O / Alizarin Red / TRAP、神经 Nissl / LFB、血管 EVG 等）与 **活体/实时尺度**（GFP/RFP、Luciferin-Luc IVIS、DHE、NIRF/ICG）。
   - 显式修正原文笔误与技术边界（例如明确 `Sirius Red` 的正确中文名为 **天狼星红染色** 而非“猩红热染色”；区分流式象限图与显微定量；明确天狼星红偏振光区分 I/III 型胶原）。
2. **8 类顶刊展示范式（`references/presentation-and-stats.md`）**
   - 原文 5 类顶刊模板：**Form 1**（*Eur Heart J* 镂空多组柱状图 & *Gut* `+`/`-` 处理矩阵柱状图）、**Form 2**（两组柱状散点 + 病灶虚线勾勒）、**Form 3**（*Science Advances* 分组配对柱状图 + 单细胞 WGA 小提琴/SuperPlot + 精确 P 值）、**Form 4**（*Cell* 普鲁士蓝低倍/高倍插图 + 3 通道颜色解卷积，**严禁附会统计图**）、**Form 5**（*Nature* 实验时间线 + 绝对面积/归一化比例双指标柱状图）。
   - 额外扩展 3 类高频范式：**Form 6**（活体 IVIS 纵向折线 + 共享光强色条）、**Form 7**（病理半定量分级如 OARSI/NAS 堆叠柱状或中位数散点）、**Form 8**（mIF 亚群组成堆叠图、细胞密度 `cells/mm²` 与相关性散点）。
3. **内置科研诚信硬门禁（Anti-Goals Guardrails）**
   - **图像契约 1A（严禁 Python 自动拉伸对比度）**：拼图模块仅接收 QuPath / Fiji 组间统一锁定 LUT 导出的 **8-bit RGB/RGBA** 展示图；一旦检测到原始 16-bit 或多通道 `minisblack` 荧光栈，立即拦截并回呼上游导出。
   - **杜绝单细胞/多视野假重复（Pseudoreplication Guard）**：强制以生物学重复（`bio_replicate_id`：动物/患者/切片编号）作为检验单位，支持按动物均值聚合或 2 组线性混合效应模型（`MixedLM`），配 SuperPlot 透明展示双层方差。
   - **杜绝编造标尺与统计值**：严格区分 4 种校准模式（`microscopy` `um_per_px` / `macro` `mm_per_px` / `radiance` 共享光强色条 / `none` 孔板整板），绝不把 Photoshop/Pillow 默认的 72-DPI 打印标签当成显微比例尺；Form 4 定性图绝不输出虚构 P 值；所有中英文图注里的 `n`、均值±SD、检验方法与 `P` 值全部锁死自 `stats_summary.json`。
4. **Depth-B 可编辑矢量发表级交付**
   - 自动拼出包含代表图网格（自动裁切统一宽高比、对比度自适应标尺、QuPath GeoJSON 裁切对齐虚线轮廓、箭头、Form 4 解卷积行、Form 5 时间线、IVIS 共享色条）与统计子图的完整多 Panel 主图 `figure_composite.{pdf,svg,png}`（强制 `pdf.fonttype = 42`、`svg.fonttype = 'none'`），并同步输出全部可独立导入 Illustrator / Inkscape 微调的子图 `panels/*.{pdf,svg,png}` 及双语 `captions_en_cn.md`。

---

## 怎么实现（Architecture & How It Works）

### 为什么不做“巨型融合 Skill”？
`qupath-pathology` 与 `fiji-skill` 各自拥有复杂的工具操作规则（例如 Fiji 有 9 份参考手册和严格的修改前人工审批门禁）。把三者强行塞进一个 `SKILL.md` 会造成上下文膨胀、触发冲突和维护撕裂。

因此本仓库采用 **「专精分工 + 轻量协作规则 + 声明式双向回呼契约」** 架构：
- **Antigravity 端**：以原生 Plugin（`plugin/plugin.json` + `plugin/rules/AGENTS.md` + `plugin/skills/staining-analysis-presentation/`）封装，通过常驻轻量规则实现**事前导出对齐 + 事后缺口回呼**，并把 `fiji-skill` 软链到 `~/.agents/skills/`（不复制源码、不重复注册自身）。
- **Codex / Claude Code 端**：直接软链同一份 `staining-analysis-presentation` 目录，Codex 可选在 `~/.codex/AGENTS.md` 末尾追加可逆的 15 行协作约定块，实现改一处全三端生效。

### 双向闭环工作流

```mermaid
flowchart LR
    UP["Upstream Skills<br/>qupath-pathology / fiji-skill"] -->|"1. Proactive export<br/>CSV/XLSX + bio_replicate_id + denominator<br/>+ group-LUT-locked 8-bit RGB + calibration"| VAL["2. validate_inputs.py<br/>(Pre-flight Gate)"]
    VAL -->|"Exit 2: NEEDS_BACKFILL<br/>backfill_tickets.json"| BF["Dispatch Backfill Ticket<br/>qupath-pathology / fiji-skill (approval gate) / user_metadata"]
    BF -->|"Missing artifact lands"| VAL
    VAL -->|"Exit 0: READY"| STATS["3. run_stats.py<br/>Pseudoreplication Guard<br/>stats_summary.json"]
    STATS --> PLOT["4. plot_stats.py<br/>Standalone Vector Plots<br/>panels/stat_*.{pdf,svg,png}"]
    PLOT --> COMP["5. compose_figure.py<br/>Depth-B Multi-Panel Figure<br/>figure_composite.{pdf,svg,png}"]
    STATS --> CAP["6. generate_captions.py<br/>Fact-Locked EN/CN<br/>captions_en_cn.md"]
```

### 仓库结构与技术栈

| 路径 | 职责 |
| :--- | :--- |
| `plugin/plugin.json` | Antigravity 插件清单（`name: "staining-workflow"`） |
| `plugin/rules/AGENTS.md` | 常驻轻量跨 Skill 协作与反向回呼规则（无 frontmatter） |
| `plugin/skills/staining-analysis-presentation/SKILL.md` | 核心下游 Skill 流程、交付契约与防违规护栏（经 RED→GREEN 压力测试） |
| `plugin/skills/staining-analysis-presentation/references/` | 三份渐进按需加载手册：`stain-atlas.md`、`presentation-and-stats.md`、`handoff-and-backfill.md` |
| `plugin/skills/staining-analysis-presentation/scripts/common.py` | 清单/表格加载、QuPath/Fiji 列名自动映射（含 BOM/`µm²` 规范化）、27+ 染色规则与顶刊样式预设 |
| `plugin/skills/staining-analysis-presentation/scripts/validate_inputs.py` | 1A RGB/photometric 门禁、4 种校准模式校验、假重复/分母/Form 4 缺口预检与 `backfill_tickets.json` |
| `plugin/skills/staining-analysis-presentation/scripts/run_stats.py` | 生物学重复嵌套聚合、`MixedLM`、ID 对齐配对检验、Welch/Two-way ANOVA、零方差兜底、双指标/mIF/纵向/相关性 |
| `plugin/skills/staining-analysis-presentation/scripts/plot_stats.py` | Forms 1–8 可编辑矢量统计图 + 像素点感知防重叠显著性括号排布 |
| `plugin/skills/staining-analysis-presentation/scripts/compose_figure.py` | Depth-B 多 Panel 自动拼图（网格、标尺、IVIS 色条、GeoJSON ROI、箭头、时间线、Form 4 解卷积） |
| `plugin/skills/staining-analysis-presentation/scripts/generate_captions.py` | 事实锁定中英文 Figure Legend、Results、Methods 与组会摘要生成器 |
| `plugin/skills/staining-analysis-presentation/examples/` | 开箱示例清单：`manifest_form5_nature_masson.yaml`、`manifest_form3_sciadv_wga.yaml` |
| `scripts/install_links.sh` | 幂等跨端安装与验证脚本（支持 `--target auto|all|antigravity|codex|claude`、`--dry-run`、`--verify`、`--no-codex-agents-md`） |
| `tests/` | 完整单元测试、审查回归测试、沙箱安装测试与端到端 CLI 示例流水线测试 |

### 技术栈与依赖
纯 Python 标准科学栈，**不依赖 `cv2`、`skimage`、`statannotations` 或 R**：
- `numpy`, `pandas`, `scipy`, `statsmodels`, `matplotlib`, `seaborn`, `Pillow`, `tifffile`, `PyYAML`, `openpyxl`（开发测试使用 `pytest`）

---

## 手动安装（Manual Installation）

### 1. 克隆仓库并自动检测本机 Agent 工具安装（推荐）
```bash
git clone https://github.com/chenpg2/staining-workflow.git ~/.local/share/staining-workflow
bash ~/.local/share/staining-workflow/scripts/install_links.sh --target auto
bash ~/.local/share/staining-workflow/scripts/install_links.sh --target auto --verify
```

### 2. 指定安装目标
```bash
# 仅装 Antigravity 插件
bash scripts/install_links.sh --target antigravity

# 仅装 Codex（并跳过修改 ~/.codex/AGENTS.md）
bash scripts/install_links.sh --target codex --no-codex-agents-md

# 仅装 Claude Code
bash scripts/install_links.sh --target claude

# 三端全装（Antigravity + Codex + Claude Code）
bash scripts/install_links.sh --target all
```

### 3. 卸载与回滚
```bash
# 移除 Antigravity 插件与三端软链
rm -rf ~/.gemini/config/plugins/staining-workflow
rm -f ~/.codex/skills/staining-analysis-presentation ~/.claude/skills/staining-analysis-presentation

# 如需恢复安装前的 ~/.codex/AGENTS.md
mv ~/.codex/AGENTS.md.bak-staining-workflow ~/.codex/AGENTS.md
```

---

## 快速上手（Quick Start）

### 在 Agent 中直接使用
- **Antigravity / Claude Code**：直接提供 QuPath 或 Fiji 导出的 CSV/XLSX 与代表图目录，例如：
  > “用 `staining-analysis-presentation` 分析这份 Masson 纤维化表和代表图，按 *Nature* Form 5 双指标 + 时间线风格拼出矢量图并生成中英文图注。如果缺总面积或标尺，请直接告诉我怎么从 QuPath/Fiji 补导。”
- **Codex**：
  > “用 `$staining-analysis-presentation` 检查这批 WGA 逐细胞数据并按 *Science Advances* Form 3 画 SuperPlot；如缺动物编号或需要锁定 LUT 导出 RGB，直接联动 `$fiji-skill` 提方案给我审批。”

### 直接通过命令行运行 5 步流水线
```bash
SKILL_DIR=~/.gemini/config/plugins/staining-workflow/skills/staining-analysis-presentation

# 1. 预检（Exit 0 = READY；Exit 2 = NEEDS_BACKFILL 并生成 out/backfill_tickets.json）
python3 "${SKILL_DIR}/scripts/validate_inputs.py" --manifest staining_manifest.yaml --out-dir out/

# 2. 统计分析（输出 stats_summary.json、stats_table.csv、methods_stats_snippet.md）
python3 "${SKILL_DIR}/scripts/run_stats.py" --manifest staining_manifest.yaml --out-dir out/stats/

# 3. 独立可编辑矢量统计子图
python3 "${SKILL_DIR}/scripts/plot_stats.py" --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/

# 4. Depth-B 多 Panel 论文主图拼图（同步保留 panels/ 独立矢量文件）
python3 "${SKILL_DIR}/scripts/compose_figure.py" --manifest staining_manifest.yaml --stats-dir out/stats/ --out-dir out/figure/

# 5. 生成事实锁定的中英文图注、Results 与 Methods
python3 "${SKILL_DIR}/scripts/generate_captions.py" --manifest staining_manifest.yaml --stats out/stats/stats_summary.json --out-dir out/figure/
```

---

## 验证与开发测试

```bash
cd ~/.local/share/staining-workflow
pytest -v
```
