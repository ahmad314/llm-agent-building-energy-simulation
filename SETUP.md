# Building Simulation Pipeline — Setup & Usage Instructions

This document provides step-by-step instructions to configure your environment and run the automated building simulation pipeline.

## PART 1 — Install OpenModelica
OpenModelica is required to compile the TEASER-generated Modelica model into a Functional Mock-up Unit (FMU).

1. Go to the official download page: [OpenModelica Windows Downloads](https://openmodelica.org/download/download-windows/.
2. Download the latest **stable** installer for your OS.
3. Run the installer and follow all default options.
4. After installation, verify by opening the **OMEdit** GUI.

**Install the AixLib Modelica Library:**
TEASER exports models that depend on the AixLib library. You must install it inside OpenModelica.
1. Open **OMEdit**.
2. Go to `Tools` → `Manage Libraries`.
3. Search for **AixLib** and click **Install**.
*(Verify that AixLib appears under `Tools → Manage Libraries → Installed`)*.

## PART 2 — Install Python Dependencies
Make sure you have **Python 3.9 or newer** installed. Open a terminal in the folder containing this package and run:

```bash
pip install -r requirements.txt
```

## PART 3 — Configure the Script
Open `src/complete_workflow.py` in any text editor and update the `# --- CONFIGURATION ---` block at the top of the file:
* `API_TOKEN`: Replace `"use_your_api_key_here"` with your actual API Bearer token for the LLM endpoint.
* `MODEL_NAME`: Change if you use a different LLM model name on your API server.
* `CSV_FILE`: Ensure this matches the exact filename of your target CSV (e.g., `"sample_buildings.csv"`).

## PART 4 — Prepare Your CSV File
Ensure your CSV file is in the `data/` folder (or adjust the path in the script accordingly). The script expects the following structure:
* **Row 1:** Column names / headers (can be in German or English).
* **Row 2:** Units.
* **Row 3:** Data types / categories.
* **Row 4 onwards:** One row per building.

## PART 5 — Run the Script
Execute the pipeline from your terminal:

```bash
python src/complete_workflow.py
```

The script will prompt you to select a building by its index, query the LLM for extraction, compile the FMU, simulate a full year, and generate a performance plot.
