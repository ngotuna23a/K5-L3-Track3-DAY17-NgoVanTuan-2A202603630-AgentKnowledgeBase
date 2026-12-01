# Báo cáo Day 17 — Agent Knowledge Base

**Ngô Văn Tuân — MSSV 2A202603630** · Ngày chạy: 01/12/2026.
**Cấu hình:** Anthropic; `MODEL_STRONG=MODEL_FAST=claude-haiku-5-5`; economy, thinking tắt, BM25 không embedding, `WORKERS=1`. Giá dùng để tính: $0,10/$0,50 mỗi triệu token input/output. AI hỗ trợ triển khai, chạy và rà soát; số liệu dưới đây lấy từ lần chạy trong workspace này.

## 0. Đọc repo

Benchmark dùng cùng client `llm.chat`, model và giới hạn 500 token cho generator; các hệ thống RAG dùng chung `generate()`/`ANSWER_SYSTEM`. Khác biệt chính là context. `usage()` lưu bộ đếm theo thread; `imap()` hợp nhất usage của worker vào bộ đếm caller qua `_merge()`. Cache giữ response và phát lại usage/latency gốc, nên rerun không làm latency hay chi phí chuẩn hóa về 0.

Metadata trang gồm `url`, `title`, `section`, `prev`, `next`, `links`, `symbols`; loader thêm `slug`, `markdown`. `next` tạo cạnh `NEXT`; `links` phục vụ `follow_links`/`LINKS_TO`; `symbols` tạo `MENTIONS`/`MEMBER_OF`. `prev` được crawl lưu làm điều hướng, nhưng builder hiện chỉ dùng `next` cho cạnh kế tiếp. Có 13 câu `single_hop`, 4 `multi_hop`, 3 `cross_component`, 2 `aggregation`, 1 `conflict`, 2 `unanswerable`. Giả thuyết thiết kế là flat khó hơn ở câu nhiều nguồn/mâu thuẫn; đây là kỳ vọng theo loại câu, không phải dự đoán được ghi trước khi chạy.

## 1. Khám phá corpus

| Section | Trang | Section | Trang | Section | Trang |
|---|---:|---|---:|---|---:|
| examples | 13 | about | 5 | graph-nexus | 3 |
| basics | 8 | best-practices | 7 | features | 12 |
| installing | 10 | integrations | 6 | timeline-js | 24 |
| timeline-react | 21 | site | 1 | **Tổng** | **110** |

Dài nhất: `graph-nexus-timeline-js-api`, 41.246 ký tự markdown; ngắn nhất: `examples-teammessages`, 105 ký tự. Có **16 cặp** gần trùng khác section, dùng Jaccard shingle 5 từ ≥0,5. Symbol theo số trang chứa: `Chart.load` 12, `Chart.layout` 10, `Chart.foreground` 8; `Chart.setProperties`, `Chart.options`, `Chart.expand`, `Chart.merge`, `Graph.neighbours` cùng 6.

Hai nhánh Timeline JS/React lặp nội dung, dễ chiếm nhiều vị trí top-k. Quy tắc và ngoại lệ nằm rải ở nhiều trang; riêng PDF có hai nguồn phát biểu trái nhau. Chunk đúng trang vì thế chưa chắc chứa đủ đoạn bằng chứng cần thiết.

## 2. Chunking, BM25, RRF

`fixed`: 499 chunk, median 1.200 ký tự. `heading`: 808 chunk, median 386, max 3.577 ký tự; khối paragraph/code không bị cắt cưỡng bức chỉ để đạt `max_chars`. Bảng là **số gold page xuất hiện trong top-6 chunk**, không phải accuracy trả lời; tên gold dưới đây viết tắt suffix slug.

| Câu | Gold page | fixed | heading |
|---|---|---:|---:|
| q01 | integrations-webgl | 1/1 | 1/1 |
| q04 | basics-combos; basics-layout-basics | 2/2 | 2/2 |
| q11 | features-pdf-export; about-security; integrations-third-party-libraries | 2/3 | 3/3 |
| q14 | timeline-js-migration; timeline-react-migration | 2/2 | 2/2 |
| q18 | about-deprecation-process; installing-upgrading | 1/2 | 1/2 |

Heading cải thiện coverage ở q11 nhưng không sửa được q18. Breadcrumb mang tên trang/section vào chunk ngắn, giúp khớp từ khóa ngay khi body dùng cách nói như “None”. Tokenizer giữ tên API đầy đủ và tách camelCase/dotted names để nối câu hỏi “WebGL support” với `GraphNexus.webGLSupport`. BM25 dùng độ dài và tần suất từ; RRF cộng theo thứ hạng thay vì cộng trực tiếp các score khác thang đo. Embedding/RRF chưa được bật trong benchmark này.

## 3. Agentic loop

| Câu | Bước | Hành động theo trace | Dừng |
|---|---:|---|---|
| q01 | 1 | answer | sufficient |
| q24 | 4 | search → search → follow_links → open_page | max_steps |
| q25 | 4 | search → open_page → follow_links → open_page | max_steps |

q24/q25 là unanswerable: có follow_links nhưng vẫn thiếu chứng cứ, cuối cùng generator abstain. Không diễn giải đây là ví dụ follow_links giải được câu answerable. Bình quân agentic dùng 2,4 lời gọi so với flat 1,0; input/output khoảng 3.804/217 so với 1.582/129 token mỗi câu. Accuracy cùng 92%, nên chi phí thêm chưa mang lại tăng accuracy tổng. q07 tăng từ 0,5 lên 1, trong khi q09 giảm từ 1 xuống 0,5. Unit test kiểm cả fallback JSON lỗi và dừng khi không có evidence mới; trace thật trên hai câu thiếu đáp án cho thấy giới hạn bước vẫn cần thiết.

## 4. Compiled wiki

Wiki có 22 topic; 16 trang duplicate được loại khi gom facts. Lint ghi 38 dòng gắn nhãn `CONFLICT`, không đồng nghĩa 38 mâu thuẫn thật. Một số cặp “core không dependency / tính năng optional cần plugin” có thể chỉ khác phạm vi.

> CONFLICT: PDF export "needs no dependency" because the writer is built in [graph-nexus-features-pdf-export] vs PDF export "requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins" [graph-nexus-about-security].

Đối chiếu [PDF Export, phần Dependencies](data/raw/graph-nexus-features-pdf-export.md) và [Security](data/raw/graph-nexus-about-security.md) xác nhận hai phát biểu cùng nói về PDF export nhưng trái nhau. Wiki q11 nêu mâu thuẫn, được judge 1; flat được 0,5. Index wiki tốn **145 calls, 400.859 input / 111.648 output token, $0,0959**: 110 notes +22 topic +13 lần rút gọn bài thiếu section cuối. Bài hoàn chỉnh được giữ qua response cache.

## 5. Knowledge graph

Tổng **994 node / 3.643 cạnh**. Node deterministic: Page 110, Section 11, Symbol 266, Object 11. Node semantic mới: Feature 143, Option 162, Event 25, Component 55, Value 92, Method 52, Library 41, Mode 26.

| Lớp | Quan hệ: số cạnh | Tổng |
|---|---|---:|
| deterministic | IN_SECTION 110; NEXT 95; LINKS_TO 347; MENTIONS 434; MEMBER_OF 256 | 1.242 |
| llm | REQUIRES 206; CONFIGURED_BY 191; DEFAULT_IS 76; ALTERNATIVE_TO 42; REPLACED_BY 28; INCOMPATIBLE_WITH 39; IGNORES 54; PART_OF 122 | 758 |
| derived | MENTIONED_IN 1.055; RELATED 588 | 1.643 |

Trong 765 triple trả về dạng mảng, nhận 758; loại 7 sai ontology (**0,92%**), 0 sai kiểm tra evidence (**0%**). Ba trang ví dụ trả prose thay vì mảng JSON, được ghi riêng và fallback về danh sách rỗng. Số 0% không chứng minh triple đúng ngữ nghĩa.

Ba triple hữu ích: `map mode REQUIRES Leaflet` ([Security](data/raw/graph-nexus-about-security.md)); `map mode INCOMPATIBLE_WITH view3d` ([3D View](data/raw/graph-nexus-features-3d-view.md)); `degrees IGNORES self links` ([Self Links](data/raw/graph-nexus-features-self-links.md)). Chúng biểu diễn prerequisite, giới hạn kết hợp và ngoại lệ API.

Triple sai lọt lưới: **`PDF chart export REQUIRES SVG-to-PDFKit`**. Evidence trích đúng câu Security nhưng câu gốc ghi **“optionally SVG-to-PDFKit”**. Ontology hợp lệ và chuỗi evidence có thật vẫn không xác nhận quan hệ bắt buộc; cần kiểm entailment/phủ định/tính optional, thay vì chỉ overlap từ. Index graph: 110 calls, 214.050/72.269 token, **$0,0575**.

## 6. GraphRAG

q11 có 6 seed, subgraph **145 node /352 cạnh, 37 trang**; cả ba gold page `pdf-export`, `security`, `third-party-libraries` đều có mặt. Top-6 của flat cũng chứa ba trang đó, cộng `architecture`, `graph-nexus`, `chart-export`. Các trang reached khác, viết tắt bằng nhóm suffix `graph-nexus-`, gồm: `about-{accessibility,performance,security}`; `api`, `api-signatures`; `basics-{architecture,chart-basics,combos,events-basics,loading-data,map-mode,time-bar}`; `best-practices-{asynchronous-javascript,cross-origin-images-cors,image-formats,obfuscation-requirements,resizing-components}`; `features-{3d-view,chart-export,fonts-and-font-icons,pdf-export}`; `installing-{importing-graph-nexus,installing-graph-nexus,upgrading,using-graph-nexus-with-plain-javascript,using-graph-nexus-with-rollup,using-graph-nexus-with-vue,using-graph-nexus-with-webpack}`; `integrations-{third-party-libraries,vue-reference,webgl}`; `timeline-js-{getting-started,obfuscation-requirements,updating}`, `timeline-react-getting-started`, cùng `graph-nexus` và `site`.

Bỏ hub cut-off làm subgraph tăng lên **342 node /1.020 cạnh**; judge q11 đổi **0 →0,5**, nhưng answer vẫn chọn phía PDFKit, không nêu mâu thuẫn. Mở rộng nhiều hơn không đảm bảo đủ context hữu ích; một thí nghiệm đơn lẻ cũng chưa chứng minh bỏ cut-off tốt hơn.

## 7. Benchmark và kiểm tra đánh giá

Chạy đủ 6×25 câu. Latency và cost theo quy tắc report của repo; cost/q dưới đây không gồm judge.

| system | accuracy | recall | latency s | calls | tokens in/out | $/q | errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| closed_book | 6% | 0% | 2,39 | 1,0 | 79/265 | 0,0001 | 0 |
| flat | 92% | 93% | 2,38 | 1,0 | 1582/129 | 0,0002 | 0 |
| agentic | 92% | 92% | 3,23 | 2,4 | 3804/217 | 0,0005 | 0 |
| wiki | 72% | 98% | 1,28 | 1,0 | 3010/118 | 0,0004 | 0 |
| graph | 76% | 90% | 1,54 | 1,0 | 4712/112 | 0,0005 | 0 |
| hybrid | 80% | 98% | 1,29 | 1,0 | 4833/119 | 0,0005 | 0 |

Theo loại câu: agentic cao nhất ở single_hop (100%) và aggregation (100%); flat ở multi_hop (100%); hybrid ở cross_component (100%); wiki ở conflict (100%). Mọi RAG đạt 100% unanswerable. Ví dụ q07, flat bỏ betweenness nên 0,5 còn agentic 1; q14 graph 0 nhưng hybrid 1. Các nhóm chỉ có 1–13 câu, nên không khái quát thành ưu thế ổn định. Recall không giải thích hết accuracy: wiki recall 98% nhưng accuracy 72%; graph q11 recall 100% vẫn được 0. Có mặt gold page khác với đủ đoạn bằng chứng và diễn giải đúng.

**Hòa vốn:** `N=C_index/(C_flat−C_system)` chỉ hữu hạn khi mẫu số dương. Dùng mean chưa làm tròn của cost/q, tiết kiệm wiki là **−$0,0001388/q**, graph **−$0,0003056/q**. Vì query đã đắt hơn flat và index còn tốn thêm, cả hai không có hòa vốn về phí trong cấu hình đo này.

**Rà soát thủ công có AI hỗ trợ**, đối chiếu reference và trang gốc, không sửa điểm benchmark:

| Cặp câu–hệ thống | Judge | Rà soát | Căn cứ |
|---|---:|---:|---|
| q01–flat | 1 | 1 | Đúng GraphNexus.webGLSupport() |
| q06–flat | 1 | 1 | Self links không ảnh hưởng PageRank/degree |
| q07–flat | 0,5 | 0,5 | Thiếu betweenness directed:true |
| q11–graph | 0 | 0,5 | Có fact PDFKit đúng nhưng chọn một phía; hướng dẫn judge quy định 0,5 cho trường hợp này |
| q24–flat | 1 | 1 | Abstain, không bịa giá license |

Đồng ý **4/5**. Judge cùng model có nguy cơ tự ưu tiên cách diễn đạt và độ dài; lỗi q11 còn cho thấy chấm không nhất quán với hướng dẫn. Đây là rà soát hỗ trợ, không phải một đánh giá độc lập mù của người học.

**Paired bootstrap:** lấy lại 25 câu có hoàn lại 1.000 lần, seed 42. Chênh lệch accuracy so flat và CI95%, đơn vị điểm phần trăm:

| system−flat | Chênh lệch | CI95% |
|---|---:|---|
| closed_book | −86 | [−96; −74] |
| agentic | 0 | [−8; 8] |
| wiki | −20 | [−38,05; −4] |
| graph | −16 | [−30; −3,95] |
| hybrid | −12 | [−26; 2] |

CI của agentic/hybrid chứa 0: chưa đủ bằng chứng hơn/kém flat trên mẫu này. Wiki/graph thấp hơn trong phép so sánh này; đây vẫn là phân tích thăm dò, chưa hiệu chỉnh nhiều so sánh. Giới hạn: một corpus hư cấu, 25 câu, một lần chạy, Haiku economy cho cả generator/judge; notes giới hạn 6.000 ký tự và topic có thể phải rút gọn. Một lượt SSL retry làm latency có nhiễu. Giá là cấu hình Haiku, không phải giá placeholder Sonnet; tổng token usage đã ghi, gồm smoke/index/judge/thí nghiệm, ước tính **$0,2264**, không phải hóa đơn Console.

## 8. Khuyến nghị

Với bộ SDK tương tự, tôi sẽ bắt đầu bằng heading BM25 + flat RAG: lần chạy này đạt 92% với ít lời gọi hơn agentic. Tôi chỉ bật agentic cho trường hợp cần đọc thêm nguồn và theo dõi việc dừng/abstain, vì CI chưa cho thấy tăng accuracy tổng. Wiki hữu ích để lộ mâu thuẫn như q11 nhưng cần kiểm nguồn và tránh mất chi tiết lúc tổng hợp; chưa có lý do chi phí để thay flat bằng wiki/graph trên corpus này. Hybrid đáng thử khi câu cross_component chiếm tỷ trọng lớn, nhưng cần bộ câu hỏi rộng hơn trước khi kết luận.
