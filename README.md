# 多语种文档识别平台（LanOCR · PaddleOCR-VL-1.8）

基于 **PaddleOCR-VL-1.8**（PP-DocLayoutV4 + PaddleOCR-VL-1.8-0.9B vLLM 推理服务）、**FastAPI** 与 **Vue 3** 构建的局域网多语种文档 OCR 识别平台，支持高棉语（柬埔寨语）等小语种与多语种混排文档的智能预处理、并发识别、对照预览与双排版模式导出。

## 核心特性

- **多格式文档解析**：支持 PDF、图片（PNG / JPG / WEBP / BMP / 多页 TIFF）与 Word（`.docx` / `.doc`）多文档批量上传。
- **质量感知预处理**：自动判定拍摄图、扫描件与电子版，多进程执行透视矫正、光照阴影均衡、纠偏、去噪与锐化，支持原图与预处理图切换对照。
- **PaddleOCR-VL-1.8 GPU 部署**：通过 vLLM 部署 `PaddleOCR-VL-1.8-0.9B`，结合 PP-DocLayoutV4 实现高精度版面分析、表格、公式、印章与多语种识别。
- **多进程 + 多线程并发与实时进度**：`ProcessPoolExecutor` 负责图像预处理，`ThreadPoolExecutor` 调度多文档/多页并发推理，通过 SSE 推送实时阶段进度条。
- **语种自动识别与标注**：支持高棉语（ភាសាខ្មែរ）、中文、英语、泰语、老挝语、缅甸语、越南语、藏语、蒙古语、维吾尔语、阿拉伯语、俄语、日语、韩语等语种识别，并在前端与导出文档中标注。
- **规范衬线视觉与对照工作台**：全站最小 `14pt` 衬线字体、统一标题规范、原文与识别结果双向高亮对照、多种纸张主题与字号行距自定义、在线编辑校对。
- **双排版模式本地导出**：支持导出 `DOCX / PDF / HTML / Markdown / TXT / JSON` 与批量 `ZIP`，可选 **对照原稿排版** 或 **阅读习惯排版**。

## 目录结构

```text
lanOCR/
├── backend/                  # FastAPI 后端
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── api/              # REST 与 SSE 路由
│       ├── core/             # 配置与 SQLite 持久化
│       ├── models/           # Pydantic 数据模型
│       └── services/         # 文档转换、预处理、PaddleOCR-VL-1.8 引擎、语种标注、任务调度、双排版导出
├── frontend/                 # Vue 3 + TypeScript + Pinia 前端
│   ├── Dockerfile
│   ├── nginx.conf
│   └── src/
│       ├── api/
│       ├── components/
│       ├── stores/
│       ├── styles/
│       └── types/
├── scripts/
│   └── smoke_test.py         # 端到端多语种与高棉语测试脚本
├── docker-compose.yml
└── .env.example
```

## Docker 一键部署

1. 下载 `PaddleOCR-VL-1.8` 推理权重：

```bash
mkdir -p /mnt/disk_2T/wangji/lanocr/models /mnt/disk_2T/wangji/lanocr/data /mnt/disk_2T/wangji/lanocr/paddleocr-cache
curl -fL https://paddle-model-ecology.bj.bcebos.com/paddlex/official_inference_model/paddle3.0.0/PaddleOCR-VL-1.8_infer.tar \
  | tar -xf - -C /mnt/disk_2T/wangji/lanocr/models
```

2. 配置环境变量并启动服务：

```bash
cp .env.example .env
docker compose up -d --build
```

3. 浏览器访问：`http://10.206.58.217:13002/`
