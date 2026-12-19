"""Shared utilities, stain rules, QuPath/Fiji adapters, and journal style presets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import matplotlib as mpl
import pandas as pd
import yaml


def _norm_header(name: str) -> str:
    """Normalize header names for alias matching (BOM, whitespace, micro signs, case)."""
    s = str(name).replace("\ufeff", "").strip()
    s = s.replace("\u00b5", "u").replace("\u03bc", "u").replace("²", "^2")
    s = re.sub(r"\s+", " ", s)
    return s.lower()


STAIN_RULES: dict[str, dict[str, Any]] = {
    # --- Cell scale ---
    "dapi": {
        "en_name": "DAPI",
        "cn_name": "DAPI 核染色",
        "scale": "cell",
        "appearance": "Blue nuclear fluorescence (uniform or punctate)",
        "mechanism": "Binds AT-rich minor groove of dsDNA",
        "meaning_en": "nuclear localization, mitotic chromosome condensation, or nuclear fragmentation in early apoptosis",
        "meaning_cn": "用于定位细胞核、评估分裂期染色体凝缩程度及早期凋亡核碎裂",
        "primary_metric": "nuclear_count_or_fragmentation_pct",
        "default_form": "form2",
        "default_observation_unit": "fov",
        "default_calibration_mode": "microscopy",
    },
    "phalloidin": {
        "en_name": "Phalloidin-488",
        "cn_name": "鬼笔环肽 F-actin 染色",
        "scale": "cell",
        "appearance": "Green filamentous cytoskeletal network bright at adherent edges",
        "mechanism": "High-affinity binding to F-actin (does not bind monomeric G-actin)",
        "meaning_en": "cell spreading, migration capacity, filopodia/invadopodia formation, and stress-fiber contractility",
        "meaning_cn": "反映细胞铺展/迁移能力、伪足数量（侵袭潜能）及应力纤维收缩力",
        "primary_metric": "cell_area_or_f_actin_intensity",
        "default_form": "form3",
        "default_observation_unit": "cell",
        "default_calibration_mode": "microscopy",
    },
    "jc1": {
        "en_name": "JC-1",
        "cn_name": "JC-1 线粒体膜电位染色",
        "scale": "cell",
        "appearance": "Red (aggregates, high Δψm) to green (monomers, low Δψm) fluorescence ratio",
        "mechanism": "Potential-dependent mitochondrial accumulation shifting emission from green to red",
        "meaning_en": "mitochondrial membrane potential (Δψm) dynamics; decreased red/green ratio indicates early apoptosis or mitochondrial toxicity",
        "meaning_cn": "反映线粒体膜电位（Δψm）动态，红/绿荧光比值下降提示早期凋亡或线粒体损伤",
        "primary_metric": "red_green_ratio",
        "default_form": "form1",
        "default_observation_unit": "fov",
        "default_calibration_mode": "microscopy",
    },
    "edu": {
        "en_name": "EdU-Click 594",
        "cn_name": "EdU 细胞增殖染色",
        "scale": "cell",
        "appearance": "Red nuclear puncta",
        "mechanism": "Thymidine analog incorporated into newly synthesized DNA during S phase",
        "meaning_en": "S-phase cell proliferation index (complementary to Ki67)",
        "meaning_cn": "量化 S 期细胞增殖比例，与 Ki67 互补",
        "primary_metric": "edu_positive_pct",
        "default_form": "form2",
        "default_observation_unit": "fov",
        "default_calibration_mode": "microscopy",
    },
    "annexin_v_pi": {
        "en_name": "Annexin V-AF488 + PI",
        "cn_name": "Annexin V / PI 凋亡染色",
        "scale": "cell",
        "appearance": "Green plasma membrane ring + red nuclear signal",
        "mechanism": "Annexin V binds externalized phosphatidylserine; PI enters membrane-compromised cells",
        "meaning_en": "distinguishes early apoptosis (Annexin V+ PI-), late apoptosis (Annexin V+ PI+), and necrosis (Annexin V- PI+)",
        "meaning_cn": "区分早期凋亡、晚期凋亡与坏死阶段（注：Q1-Q4 象限法主要适用于流式细胞术，显微成像通常定量双阳/单阳比例）",
        "primary_metric": "apoptotic_cell_pct",
        "default_form": "form1",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "sa_beta_gal": {
        "en_name": "SA-β-gal",
        "cn_name": "衰老相关 β-半乳糖苷酶染色",
        "scale": "cell",
        "appearance": "Blue-green perinuclear cytoplasmic precipitate under brightfield",
        "mechanism": "Lysosomal β-galactosidase cleavage of X-gal at pH 6.0 in senescent cells",
        "meaning_en": "cellular senescence burden quantified as percentage of SA-β-gal-positive cells",
        "meaning_cn": "量化细胞衰老比例（SA-β-gal 阳性细胞百分比）",
        "primary_metric": "sa_beta_gal_positive_pct",
        "default_form": "form2",
        "default_observation_unit": "fov",
        "default_calibration_mode": "microscopy",
    },
    "gamma_h2ax": {
        "en_name": "γ-H2AX IF",
        "cn_name": "γ-H2AX DNA 损伤焦点免疫荧光",
        "scale": "cell",
        "appearance": "Discrete fluorescent nuclear foci",
        "mechanism": "Phosphorylation of histone H2AX at Ser139 flanking DNA double-strand breaks",
        "meaning_en": "DNA double-strand break burden quantified as foci per nucleus or percentage of foci-positive nuclei",
        "meaning_cn": "量化 DNA 双链断裂负荷（每核焦点数或阳性核比例）",
        "primary_metric": "foci_per_nucleus",
        "default_form": "form3",
        "default_observation_unit": "cell",
        "default_calibration_mode": "microscopy",
    },
    # --- Tissue / section scale ---
    "he": {
        "en_name": "H&E",
        "cn_name": "苏木素-伊红 (H&E) 染色",
        "scale": "tissue",
        "appearance": "Blue-purple nuclei, pink-red cytoplasm, pale pink extracellular matrix",
        "mechanism": "Basic hematoxylin binds nucleic acids; acidic eosin binds cytoplasmic/ECM proteins",
        "meaning_en": "overall tissue architecture, lesion or necrotic core area, inflammatory infiltration, and histological grading",
        "meaning_cn": "评估组织结构完整性、病灶/坏死核心面积、炎性细胞浸润及病理评分",
        "primary_metric": "lesion_area_um2",
        "default_form": "form1",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "masson": {
        "en_name": "Masson's Trichrome",
        "cn_name": "Masson 三色染色",
        "scale": "tissue",
        "appearance": "Blue collagen fibers, red muscle/cytoplasm, dark blue-black nuclei",
        "mechanism": "Differential staining with acid fuchsin/Ponceau and aniline blue",
        "meaning_en": "tissue fibrosis quantified by absolute fibrotic area and collagen area normalized to total tissue area",
        "meaning_cn": "评估组织纤维化程度（蓝色胶原面积及占总组织面积百分比）与再生潜能",
        "primary_metric": "fibrotic_area",
        "requires_denominator_for_dual": True,
        "default_form": "form5",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "sirius_red": {
        "en_name": "Sirius Red",
        "cn_name": "天狼星红染色",
        "scale": "tissue",
        "appearance": "Crimson-red collagen fibers on pale yellow background (Type I red/yellow and Type III green under polarized light)",
        "mechanism": "Strongly acidic azo dye binding basic amino acid groups of collagen molecules",
        "meaning_en": "collagen deposition and fibrosis extent; polarized light resolves Type I/III collagen ratio",
        "meaning_cn": "定量胶原纤维面积百分比评估纤维化；偏振光下可区分 I 型（红/黄）与 III 型（绿）胶原比例（注：原文误写作“猩红热染色”，正确名称为天狼星红染色）",
        "primary_metric": "collagen_area_pct",
        "default_form": "form1",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "pas": {
        "en_name": "PAS",
        "cn_name": "过碘酸-希夫 (PAS) 染色",
        "scale": "tissue",
        "appearance": "Magenta-purple glycogen, mucins, and basement membranes; blue nuclei",
        "mechanism": "Periodic acid oxidizes vicinal glycols to aldehydes reacting with Schiff reagent",
        "meaning_en": "glycogen storage/depletion, goblet cell mucin secretion, or glomerular basement membrane thickening",
        "meaning_cn": "评估糖原储备/耗竭、杯状细胞黏液分泌及肾小球基底膜改变",
        "primary_metric": "pas_positive_area_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "tunel": {
        "en_name": "TUNEL-FITC",
        "cn_name": "TUNEL 凋亡染色",
        "scale": "tissue",
        "appearance": "Green fluorescent nuclear dots colocalized with DAPI",
        "mechanism": "Terminal deoxynucleotidyl transferase labels 3'-OH ends of fragmented DNA",
        "meaning_en": "apoptotic index quantified as percentage of TUNEL-positive nuclei",
        "meaning_cn": "量化组织凋亡指数（TUNEL 阳性核百分比），常与 cleaved-Caspase-3 互验",
        "primary_metric": "tunel_positive_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "ihc_dab": {
        "en_name": "IHC (DAB)",
        "cn_name": "免疫组化 (IHC-DAB) 染色",
        "scale": "tissue",
        "appearance": "Brown DAB chromogen precipitate with hematoxylin blue nuclear counterstain",
        "mechanism": "Antibody-targeted HRP catalyzes DAB oxidation into insoluble brown polymer",
        "meaning_en": "in situ protein localization and semi-quantitative expression (H-score, positive area %, or AOD)",
        "meaning_cn": "评估靶蛋白空间定位及半定量表达水平（H-score、阳性面积百分比或平均光密度 AOD）",
        "primary_metric": "positive_area_pct_or_h_score",
        "default_form": "form1",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "mif": {
        "en_name": "Multiplex IF / mIHC",
        "cn_name": "多重免疫荧光 (mIF / mIHC)",
        "scale": "tissue",
        "appearance": "Multi-channel pseudocolored fluorescence overlay with DAPI nuclear reference",
        "mechanism": "Tyramide signal amplification or cyclic immunofluorescence labeling multiple markers",
        "meaning_en": "cell phenotype composition (%), cell density (cells/mm²), and marker co-expression across tissue compartments",
        "meaning_cn": "解析多标志物免疫微环境亚群比例、细胞密度（cells/mm²）及表型共表达特征",
        "primary_metric": "phenotype_pct_or_density",
        "default_form": "form8",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "oil_red_o": {
        "en_name": "Oil Red O",
        "cn_name": "油红 O 染色",
        "scale": "tissue",
        "appearance": "Scarlet-red lipid droplets with pale blue hematoxylin-counterstained nuclei",
        "mechanism": "Lipid-soluble azo dye partitions into neutral triglycerides and cholesteryl esters",
        "meaning_en": "neutral lipid accumulation (hepatic steatosis % or atherosclerotic plaque lipid area)",
        "meaning_cn": "定量中性脂质沉积（肝脂肪变性面积%或动脉粥样硬化斑块脂质面积）",
        "primary_metric": "lipid_area_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "sudan_black_b": {
        "en_name": "Sudan Black B",
        "cn_name": "苏丹黑 B 染色",
        "scale": "tissue",
        "appearance": "Blue-black to black lipid granules",
        "mechanism": "Lipophilic diazo dye staining neutral lipids, phospholipids, and lipofuscin",
        "meaning_en": "lipid deposition in bone marrow macrophages, storage disorders, or lipofuscin accumulation",
        "meaning_cn": "评估脂质与磷脂沉着（骨髓巨噬细胞、脂质贮积病或脂褐素累积）",
        "primary_metric": "sudan_black_score_or_area_pct",
        "default_form": "form7",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "scarlet_red": {
        "en_name": "Scarlet Red (Sudan IV)",
        "cn_name": "猩红 (苏丹 IV) 脂质染色",
        "scale": "tissue",
        "appearance": "Bright red neutral lipid droplets",
        "mechanism": "Lipid-soluble azo dye (Sudan IV) binding neutral lipids",
        "meaning_en": "neutral lipid localization such as fat embolism tracing or subcutaneous fat necrosis",
        "meaning_cn": "示踪中性脂质沉积（与苏丹 IV 同源，常用于脂肪栓塞或皮下脂肪坏死检测）",
        "primary_metric": "lipid_area_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "bodipy": {
        "en_name": "BODIPY 493/503",
        "cn_name": "BODIPY 493/503 脂滴荧光染色",
        "scale": "tissue",
        "appearance": "Bright green fluorescent lipid droplets (493 nm Ex / 503 nm Em)",
        "mechanism": "Lipophilic boron-dipyrromethene fluorophore partitioning into neutral lipid droplets",
        "meaning_en": "quantitative lipid droplet area/intensity in live cells, cryosections, or real-time adipose remodeling",
        "meaning_cn": "定量活细胞、冷冻切片或实时成像中的脂滴面积与荧光强度",
        "primary_metric": "bodipy_area_or_mfi",
        "default_form": "form2",
        "default_observation_unit": "fov",
        "default_calibration_mode": "microscopy",
    },
    "nile_red": {
        "en_name": "Nile Red",
        "cn_name": "尼罗红脂质染色",
        "scale": "tissue",
        "appearance": "Solvatochromic fluorescence shifting green-yellow (neutral lipids) to red (polar lipids)",
        "mechanism": "Lipophilic phenoxazine dye with polarity-sensitive emission spectrum",
        "meaning_en": "neutral vs. polar lipid accumulation for steatosis quantification or high-throughput screening",
        "meaning_cn": "检测中性与极性脂质积累，常用于脂肪变性定量或高通量药物筛选",
        "primary_metric": "nile_red_mfi",
        "default_form": "form1",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "wga": {
        "en_name": "WGA",
        "cn_name": "麦胚凝集素 (WGA) 细胞膜染色",
        "scale": "tissue",
        "appearance": "Fluorescent plasma membrane outlines delineating individual cardiomyocytes",
        "mechanism": "Wheat germ agglutinin binds N-acetylglucosamine and sialic acid glycoconjugates on cell membranes",
        "meaning_en": "single-cell cardiomyocyte cross-sectional area (hypertrophy) analyzed as nested biological replicates",
        "meaning_cn": "定量心肌细胞横截面积评估心肌肥大（逐细胞嵌套数据，需按动物生物学重复分析并配小提琴/SuperPlot）",
        "primary_metric": "cross_sectional_area_um2",
        "default_form": "form3",
        "default_observation_unit": "cell",
        "default_calibration_mode": "microscopy",
    },
    "prussian_blue": {
        "en_name": "Prussian Blue (Perls)",
        "cn_name": "普鲁士蓝 (Perls) 铁染色",
        "scale": "tissue",
        "appearance": "Deep blue ferric iron deposits with pink nuclear fast red counterstain",
        "mechanism": "Potassium ferrocyanide reacts with ferric iron (Fe³⁺) in acidic solution to form insoluble ferric ferrocyanide",
        "meaning_en": "spatial distribution of tissue ferric iron storage, macrophage iron loading, or hemosiderin deposition",
        "meaning_cn": "展示组织三价铁沉积与巨噬细胞铁负荷空间分布（常结合颜色通道解卷积作定性呈现）",
        "primary_metric": "iron_positive_area_pct",
        "default_form": "form4",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "safranin_o": {
        "en_name": "Safranin O / Fast Green",
        "cn_name": "番红 O-固绿软骨染色",
        "scale": "tissue",
        "appearance": "Red-orange cartilage proteoglycans contrasted against green-blue subchondral bone",
        "mechanism": "Cationic Safranin O binds negatively charged glycosaminoglycans; Fast Green stains collagenous bone",
        "meaning_en": "articular cartilage integrity and osteoarthritis severity (OARSI score or Safranin O-positive area %)",
        "meaning_cn": "评估关节软骨蛋白聚糖完整性与骨关节炎严重度（OARSI 评分或阳性面积%）",
        "primary_metric": "oarsi_score",
        "default_form": "form7",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "alizarin_red": {
        "en_name": "Alizarin Red S",
        "cn_name": "茜素红 S 钙结节染色",
        "scale": "tissue",
        "appearance": "Deep orange-red mineralized calcium nodules",
        "mechanism": "Chelates calcium ions in mineralized extracellular matrix",
        "meaning_en": "osteogenic differentiation and matrix mineralization",
        "meaning_cn": "评估成骨分化与钙盐矿化沉积水平",
        "primary_metric": "mineralized_area_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "none",
    },
    "trap": {
        "en_name": "TRAP",
        "cn_name": "抗酒石酸酸性磷酸酶 (TRAP) 染色",
        "scale": "tissue",
        "appearance": "Wine-red / purple-red multinucleated osteoclasts along bone trabeculae",
        "mechanism": "Tartrate-resistant acid phosphatase enzymatic cleavage of naphthol AS-BI phosphate",
        "meaning_en": "osteoclast number and bone resorption surface (N.Oc/BS or Oc.S/BS)",
        "meaning_cn": "定量破骨细胞数量及骨吸收表面比例（N.Oc/BS、Oc.S/BS）",
        "primary_metric": "n_oc_per_bs",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "nissl": {
        "en_name": "Nissl (Cresyl Violet)",
        "cn_name": "尼氏染色",
        "scale": "tissue",
        "appearance": "Deep blue-violet neuronal somata and rough ER Nissl bodies",
        "mechanism": "Basic aniline dye binds cytoplasmic rRNA in neuronal Nissl bodies",
        "meaning_en": "neuronal survival density and chromatolysis in CNS injury models",
        "meaning_cn": "评估神经元存活密度与神经损伤程度",
        "primary_metric": "surviving_neurons_per_mm2",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    "lfb": {
        "en_name": "Luxol Fast Blue (LFB)",
        "cn_name": "劳克坚牢蓝 (LFB) 髓鞘染色",
        "scale": "tissue",
        "appearance": "Bright turquoise-blue myelinated white matter tracts",
        "mechanism": "Alcohol-soluble copper phthalocyanine dye binds myelin lipoproteins",
        "meaning_en": "myelin integrity and demyelination lesion area %",
        "meaning_cn": "评估中枢神经髓鞘完整性与脱髓鞘面积百分比",
        "primary_metric": "myelin_area_pct",
        "default_form": "form2",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
    # --- In-vivo / real-time scale ---
    "gfp_rfp": {
        "en_name": "GFP/RFP Reporter",
        "cn_name": "GFP/RFP 荧光报告成像",
        "scale": "in_vivo",
        "appearance": "Whole-body or regional green/red fluorescence signal",
        "mechanism": "Transgenic promoter-driven fluorescent protein expression",
        "meaning_en": "in vivo lineage tracing, cell migration, and spatiotemporal promoter activity",
        "meaning_cn": "活体追踪细胞迁移、谱系示踪及基因表达时空图谱",
        "primary_metric": "radiant_efficiency",
        "default_form": "form6",
        "default_observation_unit": "sample",
        "default_calibration_mode": "radiance",
    },
    "luciferin_luc": {
        "en_name": "Luciferin-Luc Bioluminescence",
        "cn_name": "荧光素酶活体生物发光 (IVIS)",
        "scale": "in_vivo",
        "appearance": "Pseudocolor bioluminescence photon flux heatmap overlaid on animal photograph",
        "mechanism": "Luciferase oxidizes D-luciferin in an ATP- and O2-dependent light-emitting reaction",
        "meaning_en": "longitudinal tumor burden or cell engraftment quantified as total photon flux (p/s)",
        "meaning_cn": "纵向活体定量肿瘤负荷或移植细胞存活（总光子通量 p/s）",
        "primary_metric": "total_flux_p_s",
        "default_form": "form6",
        "default_observation_unit": "sample",
        "default_calibration_mode": "radiance",
    },
    "dhe": {
        "en_name": "DHE (Superoxide)",
        "cn_name": "DHE 超氧阴离子荧光染色",
        "scale": "in_vivo",
        "appearance": "Red nuclear fluorescence",
        "mechanism": "Dihydroethidium oxidized by superoxide anions into ethidium/2-hydroxyethidium intercalating DNA",
        "meaning_en": "in situ reactive oxygen species (ROS) / superoxide burden and antioxidant efficacy",
        "meaning_cn": "评估原位超氧阴离子 ROS 水平与抗氧化干预效果",
        "primary_metric": "dhe_fluorescence_fold",
        "default_form": "form3",
        "default_observation_unit": "sample",
        "default_calibration_mode": "microscopy",
    },
}

STAIN_ALIASES: dict[str, str] = {
    "h&e": "he",
    "he": "he",
    "h&e染色": "he",
    "he染色": "he",
    "苏木素伊红": "he",
    "masson": "masson",
    "masson's trichrome": "masson",
    "masson trichrome": "masson",
    "masson染色": "masson",
    "马松染色": "masson",
    "sirius red": "sirius_red",
    "sirius_red": "sirius_red",
    "picrosirius red": "sirius_red",
    "天狼星红": "sirius_red",
    "天狼星红染色": "sirius_red",
    "猩红热": "sirius_red",
    "猩红热染色": "sirius_red",
    "oil red o": "oil_red_o",
    "oro": "oil_red_o",
    "油红o": "oil_red_o",
    "油红o染色": "oil_red_o",
    "pas": "pas",
    "pas染色": "pas",
    "tunel": "tunel",
    "tunel-fitc": "tunel",
    "ihc": "ihc_dab",
    "ihc (dab)": "ihc_dab",
    "ihc_dab": "ihc_dab",
    "dab": "ihc_dab",
    "免疫组化": "ihc_dab",
    "mif": "mif",
    "mihc": "mif",
    "多重免疫荧光": "mif",
    "wga": "wga",
    "wga染色": "wga",
    "prussian blue": "prussian_blue",
    "perls": "prussian_blue",
    "普鲁士蓝": "prussian_blue",
    "普鲁士蓝染色": "prussian_blue",
    "dapi": "dapi",
    "phalloidin": "phalloidin",
    "phalloidin-488": "phalloidin",
    "jc-1": "jc1",
    "jc1": "jc1",
    "edu": "edu",
    "edu-click 594": "edu",
    "annexin v": "annexin_v_pi",
    "annexin v-af488 + pi": "annexin_v_pi",
    "sa-beta-gal": "sa_beta_gal",
    "sa-β-gal": "sa_beta_gal",
    "β-gal": "sa_beta_gal",
    "γ-h2ax": "gamma_h2ax",
    "gamma-h2ax": "gamma_h2ax",
    "safranin o": "safranin_o",
    "番红o": "safranin_o",
    "alizarin red": "alizarin_red",
    "alizarin red s": "alizarin_red",
    "茜素红": "alizarin_red",
    "trap": "trap",
    "nissl": "nissl",
    "尼氏染色": "nissl",
    "lfb": "lfb",
    "luxol fast blue": "lfb",
    "bodipy": "bodipy",
    "bodipy 493/503": "bodipy",
    "nile red": "nile_red",
    "sudan black b": "sudan_black_b",
    "scarlet red": "scarlet_red",
    "sudan iv": "scarlet_red",
    "gfp/rfp": "gfp_rfp",
    "luciferin-luc": "luciferin_luc",
    "ivis": "luciferin_luc",
    "dhe": "dhe",
}

NATIVE_COLUMN_ALIASES: dict[str, list[str]] = {
    "source_image": ["source_image", "image", "label", "slice", "slide", "file", "filename", "image name", "core"],
    "group": ["group", "treatment", "condition", "cohort"],
    "bio_replicate_id": [
        "bio_replicate_id",
        "animal_id",
        "mouse_id",
        "patient_id",
        "sample_id",
        "subject_id",
        "replicate",
        "bio_id",
    ],
    "class": ["class", "classification", "phenotype", "cell_type"],
    "roi_area": ["roi_area_mm2", "roi_area_um2", "area um^2", "total_area", "tissue_area", "heart_area", "area"],
}

JOURNAL_PRESETS: dict[str, dict[str, Any]] = {
    "nature": {
        "name": "nature",
        "panel_case": "lower",
        "palette": ["#222222", "#D62728", "#1F77B4", "#2CA02C", "#FF7F0E", "#9467BD", "#8C564B"],
        "markers": ["o", "s", "^", "D", "v", "P"],
        "bar_style": "filled",
        "p_style": "stars",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
    "cell": {
        "name": "cell",
        "panel_case": "upper",
        "palette": ["#1B4F72", "#C0392B", "#1E8449", "#B7950B", "#6C3483", "#2E86C1"],
        "markers": ["o", "s", "^", "D", "v", "P"],
        "bar_style": "filled",
        "p_style": "stars",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
    "ehj": {
        "name": "ehj",
        "panel_case": "upper",
        "palette": ["#1B3B6F", "#B22222", "#5DA9E9", "#E68A00", "#2A9D8F", "#6D597A"],
        "markers": ["o", "o", "o", "o", "s", "^"],
        "bar_style": "open",
        "p_style": "stars",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.9,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
    "gut": {
        "name": "gut",
        "panel_case": "upper",
        "palette": ["#7F7F7F", "#D94F8C", "#2A9D8F", "#7B61A8", "#E76F51", "#264653"],
        "markers": ["o", "o", "o", "o", "s", "^"],
        "bar_style": "filled",
        "p_style": "stars",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.85,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
    "science_advances": {
        "name": "science_advances",
        "panel_case": "upper",
        "palette": ["#8C8C8C", "#8DA0CB", "#E78AC3", "#66C2A5", "#FC8D62", "#A6D854"],
        "markers": ["o", "o", "s", "^", "D", "v"],
        "bar_style": "filled",
        "p_style": "exact",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.85,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
    "okabe_ito": {
        "name": "okabe_ito",
        "panel_case": "upper",
        "palette": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"],
        "markers": ["o", "s", "^", "D", "v", "P"],
        "bar_style": "filled",
        "p_style": "exact",
        "rc": {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 8,
            "axes.titlesize": 9,
            "axes.labelsize": 8,
            "xtick.labelsize": 7.5,
            "ytick.labelsize": 7.5,
            "legend.fontsize": 7,
            "axes.linewidth": 0.85,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        },
    },
}


def normalize_stain_key(name: str) -> str:
    """Resolve English/Chinese/typo stain name to a canonical STAIN_RULES key."""
    cleaned = str(name or "").strip().lower()
    cleaned = cleaned.replace("’", "'")
    if cleaned in STAIN_RULES:
        return cleaned
    if cleaned in STAIN_ALIASES:
        return STAIN_ALIASES[cleaned]
    compact = re.sub(r"[\s\-_/]+", "_", cleaned)
    if compact in STAIN_RULES:
        return compact
    # Longest aliases first with word boundaries for ASCII aliases so e.g. 'DHE' never matches 'he'
    for alias, target in sorted(STAIN_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True):
        if alias.isascii():
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", cleaned):
                return target
        else:
            if alias in cleaned:
                return target
    return compact or "unknown"


def resolve_calibration_mode(img_cfg: dict[str, Any], manifest: dict[str, Any]) -> str:
    """Resolve effective image calibration mode using per-image override or stain default."""
    if img_cfg.get("calibration_mode"):
        return str(img_cfg["calibration_mode"]).strip().lower()
    stain_key = normalize_stain_key(img_cfg.get("stain") or manifest.get("stain", ""))
    if stain_key in STAIN_RULES and STAIN_RULES[stain_key].get("default_calibration_mode"):
        return str(STAIN_RULES[stain_key]["default_calibration_mode"]).lower()
    manifest_key = manifest.get("stain_key") or normalize_stain_key(manifest.get("stain", ""))
    if manifest_key in STAIN_RULES and STAIN_RULES[manifest_key].get("default_calibration_mode"):
        return str(STAIN_RULES[manifest_key]["default_calibration_mode"]).lower()
    return "microscopy"


def get_journal_style(preset: str = "nature") -> dict[str, Any]:
    """Return an editable-vector journal styling dictionary."""
    key = str(preset or "nature").strip().lower().replace(" ", "_")
    base = JOURNAL_PRESETS.get(key, JOURNAL_PRESETS["nature"])
    return {
        "name": base["name"],
        "panel_case": base["panel_case"],
        "palette": list(base["palette"]),
        "markers": list(base["markers"]),
        "bar_style": base["bar_style"],
        "p_style": base["p_style"],
        "rc": dict(base["rc"]),
    }


def apply_matplotlib_style(style: dict[str, Any]) -> None:
    """Apply matplotlib rcParams enforcing TrueType PDF and editable SVG text."""
    mpl.rcParams.update(style["rc"])
    mpl.rcParams["pdf.fonttype"] = 42
    mpl.rcParams["ps.fonttype"] = 42
    mpl.rcParams["svg.fonttype"] = "none"


def resolve_path(path_value: str | Path, base_dir: Path) -> Path:
    p = Path(path_value)
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()


def load_manifest(path: Path) -> dict[str, Any]:
    """Load YAML or JSON manifest and annotate _base_dir for relative path resolution."""
    mpath = Path(path).resolve()
    raw = mpath.read_text(encoding="utf-8")
    if mpath.suffix.lower() == ".json":
        data = json.loads(raw)
    else:
        data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Manifest must be a mapping/object: {mpath}")
    data = dict(data)
    data["_manifest_path"] = str(mpath)
    data["_base_dir"] = str(mpath.parent)
    data["stain_key"] = normalize_stain_key(data.get("stain", ""))
    return data


def load_table(path: Path) -> pd.DataFrame:
    """Load CSV (UTF-8/BOM safe), TSV, or Excel (.xlsx) and strip header whitespace."""
    tpath = Path(path)
    suffix = tpath.suffix.lower()
    if suffix == ".xlsx":
        df = pd.read_excel(tpath, engine="openpyxl")
    elif suffix == ".tsv":
        df = pd.read_csv(tpath, sep="\t", encoding="utf-8-sig")
    else:
        df = pd.read_csv(tpath, encoding="utf-8-sig")
    df.columns = [str(c).replace("\ufeff", "").strip() for c in df.columns]
    return df


def _find_col(norm_to_orig: dict[str, str], candidates: list[str | None]) -> str | None:
    for cand in candidates:
        if not cand:
            continue
        key = _norm_header(cand)
        if key in norm_to_orig:
            return norm_to_orig[key]
    return None


def resolve_columns(
    df: pd.DataFrame,
    manifest: dict[str, Any],
    dataset_cfg: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Map QuPath/Fiji/custom columns into canonical names and clean NaN metric rows."""
    cfg = dataset_cfg or {}
    out = df.copy()
    norm_to_orig = {_norm_header(c): c for c in out.columns}
    col_map: dict[str, str] = {}
    user_map = dict(manifest.get("column_map") or {})
    user_map.update(cfg.get("column_map") or {})

    # Standard semantic columns
    for canonical, aliases in NATIVE_COLUMN_ALIASES.items():
        explicit = cfg.get(f"{canonical}_column") or user_map.get(canonical)
        matched = _find_col(norm_to_orig, [explicit, *aliases])
        if matched is not None:
            col_map[canonical] = matched
            if canonical not in out.columns:
                out[canonical] = out[matched]

    # Metric column: if caller explicitly configured metric_column / column_map['metric'], never silently fallback
    design = str(cfg.get("design", "")).strip().lower()
    explicit_metric = cfg.get("metric_column") or user_map.get("metric")
    if explicit_metric:
        metric_candidates = [explicit_metric]
    else:
        metric_candidates = [
            "metric",
            "Positive %",
            "%Area",
            "H-score",
            "DAB: Mean",
            "Cell: Area",
            "Mean",
            "IntDen",
            "RawIntDen",
            "Area um^2",
            "Area",
        ]
    metric_col = _find_col(norm_to_orig, metric_candidates)
    dropped_nan = 0
    if metric_col is not None and design not in {"mif_composition", "correlation"}:
        col_map["metric"] = metric_col
        out["metric"] = pd.to_numeric(out[metric_col], errors="coerce")
        before = len(out)
        out = out.dropna(subset=["metric"]).reset_index(drop=True)
        dropped_nan = before - len(out)

    # Denominator column (e.g., total tissue / heart area for Form 5 dual-metric)
    explicit_denom = cfg.get("denominator_column") or user_map.get("denominator")
    if explicit_denom:
        denom_candidates = [explicit_denom]
    else:
        denom_candidates = [
            "denominator",
            "total_area",
            "total_tissue_area",
            "heart_area",
            "total_heart_area",
            "Area um^2",
            "Area",
        ]
    denom_col = _find_col(norm_to_orig, denom_candidates)
    if denom_col is not None and (explicit_denom or denom_col != metric_col):
        col_map["denominator"] = denom_col
        out["denominator"] = pd.to_numeric(out[denom_col], errors="coerce")

    # Optional two-way factors, timepoint, class, correlation x/y
    for extra in ("factor_a", "factor_b", "timepoint", "x_column", "y_column", "class_column", "roi_area_column"):
        target_name = extra.replace("_column", "")
        cand = cfg.get(extra) or user_map.get(target_name)
        matched = _find_col(norm_to_orig, [cand, target_name])
        if matched is not None:
            col_map[target_name] = matched
            if target_name not in out.columns:
                out[target_name] = out[matched]

    report = {
        "column_map": col_map,
        "dropped_nan_metric_rows": dropped_nan,
        "rows_after_clean": len(out),
    }
    return out, report


def extract_metadata_from_source(
    df: pd.DataFrame,
    dataset_cfg: dict[str, Any],
    base_dir: Path | None = None,
) -> pd.DataFrame:
    """Enrich DataFrame with group / bio_replicate_id / factors from regex or sample_metadata."""
    out = df.copy()
    pattern = dataset_cfg.get("source_regex")
    if pattern and "source_image" in out.columns:
        extracted = out["source_image"].astype(str).str.extract(pattern)
        for col in extracted.columns:
            if col not in out.columns or out[col].isna().all():
                out[col] = extracted[col]
            else:
                out[col] = out[col].fillna(extracted[col])

    sample_meta = dataset_cfg.get("sample_metadata")
    if sample_meta:
        if isinstance(sample_meta, (str, Path)):
            mpath = resolve_path(sample_meta, base_dir or Path.cwd())
            meta_df = load_table(mpath)
        elif isinstance(sample_meta, list):
            meta_df = pd.DataFrame(sample_meta)
        elif isinstance(sample_meta, dict):
            meta_df = pd.DataFrame(
                [{"source_image": k, **(v if isinstance(v, dict) else {"group": v})} for k, v in sample_meta.items()]
            )
        else:
            meta_df = pd.DataFrame()

        if not meta_df.empty:
            join_key = None
            for cand in ("source_image", "bio_replicate_id", "Image", "Label"):
                if cand in meta_df.columns and cand in out.columns:
                    join_key = cand
                    break
            if join_key:
                add_cols = [c for c in meta_df.columns if c != join_key and c not in out.columns]
                if add_cols:
                    out = out.merge(meta_df[[join_key, *add_cols]].drop_duplicates(join_key), on=join_key, how="left")
    return out
