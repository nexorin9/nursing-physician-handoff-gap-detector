# 护理交班-医生查房信息断层检测系统

将护理交班系统与医生病程记录在时间轴上对齐，检测「护理记录了但医生没处理」「医生处理了但护理没记录」的信息断层，输出给护士长和医务科做质量追溯，防止医疗纠纷隐患。

## 核心功能

- **时间链构建**：将护理交班事件与医生查房事件按患者 ID 聚合，在时间轴上排序
- **断层检测**：
  - 类型 A：护理记录了但医生没处理
  - 类型 B：医生处理了但护理没记录
  - 类型 C：双方都记录了但时间矛盾
- **彩色 CLI 报告**：使用 Rich 库输出彩色检测结果
- **HTML 可视化看板**：Chart.js 图表展示科室级断层统计

## 技术栈

- Python（核心引擎）：数据适配层 + 时序对齐引擎 + 断层检测规则引擎
- TypeScript/Node.js（CLI + HTML 可视化）

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 生成示例数据并运行检测

```bash
python main.py --input data/ --output results.json
```

### 查看彩色报告

```bash
python main.py --input data/ --output results.json --format colored
```

### 启动 HTML 可视化看板

```bash
# 启动任意 HTTP 服务器
cd web
python -m http.server 8080
```

然后在浏览器打开 `http://localhost:8080/index.html`

## 项目结构

```
nursing-physician-handoff-gap-detector/
├── src/
│   ├── data/           # 数据适配层
│   └── engine/        # 断层检测引擎
├── src-cli/           # TypeScript CLI 工具
├── web/               # HTML 可视化看板
├── data/              # 示例数据
├── tests/             # 单元测试
└── README.md
```

## 断层检测类型

| 类型 | 描述 |
|------|------|
| A | 护理记录了某事项（如「发热38.5℃已告知医生」），但医生查房记录中无对应处理 |
| B | 医生查房记录了某处理措施（如「开了退热医嘱」），但护理交班记录中无对应记录 |
| C | 双方都有记录，但时间上存在矛盾（如护理记录「20:00发热」但医生记录「19:30已处理」） |

## 适用场景

- 护士长质量追溯
- 医务科医疗安全监控
- 科室交接班管理
- 医疗纠纷预防

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |