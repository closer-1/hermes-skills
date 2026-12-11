# 台湾版素材工作流配置包（freedumx 专用）

配套主工作流：Universal Performance Creative Workflow v1.0（用户提供的母版）
用法：4个配置包 + 主工作流 → 直接跑，不改主模板。

---

## 1. Market Profile（固定）

```
Market / Country: 台灣（Taiwan）
Primary language: 繁體中文（台灣用法）
Secondary language: 英文（仅品牌名、产品名、型号保留）
Currency: TWD（新台幣），符号 NT$ 放数字前
Units: 公分 cm / 公斤 kg / 公釐 mm

Target audience: 25-45 歲，中小企業主、自媒體經營者、
  電商賣家、想學 AI 工具提升效率的上班族

Local cultural cues:
  - LINE 是台灣最主要通訊軟體（不是 WhatsApp）
  - 超商密度全球第二，取貨/繳費文化強
  - 對「賺錢」「快速致富」有戒心，偏好「實際可操作」
  - 繁中排印嚴禁簡體詞彙混入

Local seasonal cues:
  - 農曆春節（1-2月）、開學（9月）、雙11、年末
  - 台灣無感恩節/黑五文化，別照搬美式節慶

Platform mix: Meta(FB+IG)主 / LINE官方帳號私域 / YouTube長教學 / TikTok偏弱

Restricted claims or imagery:
  - 不得「保證獲利」「保證學會」「一定賺錢」
  - 不得冒用名人（黃仁勳、張忠謀、郭台銘等）
  - 不得「國家認證」「政府補助」除非有實據
  - 課程類不得暗示「就業保證」

Required disclosures:
  - 課程類需標明「線上課程，非實體授課」
  - 需標明退款政策（7天）
  - 有加購需明示加購價

Preferred communication style: 直接、務實、具體案例，避免浮誇
Forbidden stereotypes: 藹體字、大陸用語、刻板印象、簡體UI截圖
```

### 台湾用词替换表（铁律）
```
视频→影片  链接→連結  软件→軟體  质量→品質
信息→資訊  数据→資料  互联网→網路  代码→程式碼
优化→優化  默认→預設  保存→儲存  打印→列印
```

---

## 2. Category Profile（固定：知识付费 AI 课）

```
Category: 知識付費 / 線上課程（AI 工具教學類）

Primary purchase motivation:
  - 用 AI 提升工作效率、減少重複勞動
  - 跟上潮流，怕落後
  - 靠 AI 增加收入（但不敢明說）

Top pain points:
  - 學了不會用，工具太多不知從哪開始
  - 怕課程是空話，講理論不教實作
  - 怕買了看不完、浪費錢
  - 怕被推銷話術騙

Decision criteria:
  - 講師是否真實存在、有無作品
  - 是否有實際操作畫面（不是只講概念）
  - 台灣知識付費心理價位：
      NT$1,000-3,000 = 可衝動決策區間
      NT$3,000+     = 需要更多信任建設
  - 是否永久觀看、有無退款

Required technical facts: 課程節數、模組數、觀看期限、
  是否需要額外付費工具（如 ChatGPT Plus）、支援裝置

Usage context: 手機為主（通勤/睡前），也會在電腦跟做實作

Common objections:
  - 「我沒基礎學得會嗎」
  - 「會不會又是話術」
  - 「買了沒時間看怎麼辦」
  - 「AI 變化太快，這課會不會過時」

Permitted claims: 具體節數/模組數/實作項目、「永久觀看」、「7天退款」
Restricted claims: 「保證學會」「保證賺錢」、虛構原價/學員數/好評、「限量」除非真限量

Category-specific visual risks:
  - 螢幕截圖若為簡體中文，台灣用戶會警覺
  - 用微信/小紅書/抖音 UI 當示意圖會扣分
  - 講師照片需真實，不能 AI 生成臉（同一人不能每張不同臉）

Category-specific QA:
  1. 所有截圖必須繁體中文
  2. 若有 LINE 畫面，必須是台灣 LINE 樣式
  3. 價格幣種必須 TWD / NT$
  4. 不得出現簡體字
  5. 講師形象跨素材一致
```

---

## 3. Brand Profile（freedumx）

```
Brand name: Freedumx（頁面品牌）
講師品牌: Ethan / YouTube 學長（20萬+訂閱）
Brand positioning: 實戰型 AI 教學，不講空話
Brand personality: 務實、直接、像朋友教的
Tone of voice: 口語化、具體、不誇大
Logo asset: Freedumx 字標
Brand colors: 依現有落地頁（深色底 + 高對比）
Approved fonts: 思源黑體 / Noto Sans TC 系列
Mandatory brand elements: 講師 Ethan 的 YouTube 學長身份
Flexible: 配色、版式
Forbidden: 簡體字、虛構講師身份
```

---

## 4. Product Profile（三选一，每批只填一个）

```
⚠️ 2026-11 实测修正：线上早鳥价已是 **NT$1,504**（原價 NT$9,504，market=tw）。旧记录 NT$2,450 已过时。
  Claude Code 课：market=tw → NT$1,504 / market=hk → HK$367 / market=us → $47（三档≈US$47等值）。
  另注：页内「每天 HK$1」是香港口径，TW 应为 NT$1,504÷365 ≈ NT$4.1/天。

【課 A】LINE AI 超級助理實戰課
SKU: line-ai-assistant
Verified: 7 大模組、26 節、早鳥 NT$1,504（原價 NT$9,504）、
  永久觀看、7天退款
  核心: 指令/知識/轉真人三層架構
  實作: AI客服、團隊助理、AI員工、圖文選單、多平台排程、客服報表

【課 B】AI 自動化建站實戰課
SKU: ai-website-course
Verified: 早鳥 NT$12,800（原價需確認）、永久觀看、7天退款
  核心: AI 建站、版面、表單、上線收單

【課 C】Grok Bot AI 助理課
SKU: grok-bot-ai-assistant
Verified: ⚠️ 價格與節數需先確認
```

---

## 5. 台湾专属新增规则：支付适配 QA

```
每张素材导流前必须确认（这是实盘踩过的坑）：
  1. 结账页币种 = TWD（NT$），不是 HKD
  2. 支付方式含「街口支付」
  3. 不含香港限定方式（FPS 轉數快）
  4. 落地页 CTA 链接 market 参数 = tw
素材层不得出现「HK$」「港幣」的暗示（香港街景、香港用語、港幣符號）
参考 skill: saas-checkout-market-param-diagnosis
```

---

## 6. 台湾 KPI 基准（2026 Q4 实测）

| 指标 | 基准 | freedumx 实测 | 判断 |
|---|---|---|---|
| CPM | NT$600-1,400 ($20-45) | ~$23.71 | ✅ 优秀 |
| CTR | 1.0-2.5% | 待导出 | — |
| 落地页浏览率 | 5-12% | 2.07% | ⚠️ 偏低 |
| 结账发起率 | 8-15% | 18.7% | ✅ 很好 |
| **结账→成交** | **25-40%** | **7.1%** | ❌ 严重异常 |

### 诊断规则
```
CTR高 + CVR低  → 落地页/支付问题
CTR低 + CVR高  → 换 Hook 与首屏
两者皆高       → Winner，做单变量变体
两者皆低       → 重建 Concept，别只换色
ROAS降+频率升  → 创意疲劳，换变体
```

---

## 7. 台湾负面清单（放进每个 Prompt 的 Avoid）

```
Avoid:
  任何簡體字 / 大陸用語（視頻、鏈接、軟件、質量、信息）
  微信、小紅書、抖音 UI 截圖
  港幣符號 HK$、香港街景
  美國節慶（感恩節、黑五）
  對「賺錢」的過度暗示
  講師 AI 生成的臉
  簡體中文課程截圖
```

---

## 8. 生图工具链（本机能力）

- **Pollinations.ai**：免费、无API key、`nologo=true` 去水印
  - 限制：每 IP 每 45 秒 1 张；**不支持中文文字**（必乱码）
  - 用法：只生成**无文字场景背景**
- **PIL 代码排版**：AI 背景 + 叠加繁体中文文案，文字 100% 准确
- 字体路径：`/root/.hermes/fonts`（已装繁体字体）
- 本机无其他图像生成模型/API key，不能凭空生成实拍感人物图
