# Nursing-Physician Handoff Gap Detector

Aligns nursing shift handoff records with physician progress notes on a timeline, detecting information gaps where "nursing documented but physician did not act" or "physician acted but nursing did not document", outputting reports for head nurses and the medical affairs department for quality tracing and medical dispute prevention.

## Core Features

- **Timeline Construction**: Aggregates nursing handoff events and physician rounds events by patient ID and sorts them on a timeline
- **Gap Detection**:
  - Type A: Nursing documented something (e.g., "fever of 38.5°C reported to physician") but no corresponding action appears in physician progress notes
  - Type B: Physician documented a treatment measure (e.g., "ordered antipyretic prescription") but no corresponding record appears in nursing handoff notes
  - Type C: Both parties have records, but the timing is contradictory (e.g., nursing notes "fever at 20:00" but physician notes "treated at 19:30")
- **Colored CLI Reports**: Uses the Rich library to output colored detection results
- **HTML Visualization Dashboard**: Chart.js charts display department-level gap statistics

## Tech Stack

- Python (core engine): data adapter layer + temporal alignment engine + gap detection rule engine
- TypeScript/Node.js (CLI + HTML visualization)

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Generate Sample Data and Run Detection

```bash
python main.py --input data/ --output results.json
```

### View Colored Report

```bash
python main.py --input data/ --output results.json --format colored
```

### Start HTML Visualization Dashboard

```bash
# Start any HTTP server
cd web
python -m http.server 8080
```

Then open `http://localhost:8080/index.html` in your browser.

## Project Structure

```
nursing-physician-handoff-gap-detector/
├── src/
│   ├── data/           # Data adapter layer
│   └── engine/        # Gap detection engine
├── src-cli-           # TypeScript CLI tool
├── web/               # HTML visualization dashboard
├── data/              # Sample data
├── tests/             # Unit tests
└── README.md
```

## Gap Detection Types

| Type | Description |
|------|-------------|
| A | Nursing documented an event (e.g., "fever 38.5°C reported to physician") but no corresponding action appears in physician rounds record |
| B | Physician documented a treatment measure (e.g., "ordered antipyretic") but no corresponding record appears in nursing handoff notes |
| C | Both parties have records but the timing contradicts (e.g., nursing notes "fever at 20:00" but physician notes "treated at 19:30") |

## Use Cases

- Head nurse quality tracing
- Medical affairs department medical safety monitoring
- Department shift management
- Medical dispute prevention

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
