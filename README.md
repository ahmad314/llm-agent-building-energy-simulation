# AI and LLM-Agent Workflows for Next-Generation Building Energy Simulation

## 📌 Project Overview
Building energy simulations rely on numerous input parameters. However, real-world data is often inaccurate, incomplete, or inconsistent. Manual extraction and simulation of this data is time-consuming, error-prone, and not scalable for large building stocks, limiting the efficiency and reliability of simulations for refurbishment and climate-neutral planning. 

This project introduces a robust, automated workflow that extracts parameters, runs energy simulations, and calculates the annual energy demand of a given building using Large Language Models (LLMs) as a semantic interpretation layer.

## ⚙️ End-to-End Pipeline Architecture
The automated workflow is built in Python and connects raw data directly to advanced physics engines.

![Schematic Diagram of the Workflow](images/schematic_diagram_of_the_workflow.png)

*Figure 1: High-level schematic of the data pipeline.*

1. **Data Ingestion:** Loads heterogeneous building data from a CSV file.
2. **LLM Extraction:** An LLM processes the structured data and extracts mandatory archetype parameters and physical envelope constraints.
3. **TEASER Integration:** The Python-based TEASER library automatically generates a building energy model based on the extracted parameters.
4. **OpenModelica Compilation:** The generated model is compiled using OpenModelica and exported as a Functional Mock-up Unit (FMU).
5. **Simulation & Results:** The FMU is simulated using `FMPy` to produce time-resolved results.

## 🧠 LLM as a Semantic Interpretation Layer
Instead of relying on fixed column names or rigid parsers, the LLM acts as an intelligent bridge between messy CSV data and the TEASER building simulation tool. It interprets multilingual headers (e.g., German/English), inconsistent formatting, and mapping disparate terms to standardized parameters using a strict "Hierarchy of Truth" (Renovated Values > Original Values > Default Fallbacks).

![LLM Extracted Parameters](images/llm_extracted_parameters.jpg)

*Figure 2: Console output demonstrating the LLM successfully formatting messy, multilingual inputs into clean JSON architecture and physics parameters.*

## 🚀 Quick Start
Please refer to the [SETUP.md](SETUP.md) file for detailed instructions on installing OpenModelica, the AixLib library, and the required Python dependencies.

**Running the Pipeline:**

```bash
python src/complete_workflow.py
```

## 📊 Results
The workflow was successfully validated on a dataset of 50 buildings. The pipeline dynamically compiled the FMU and simulated a full 365-day year, correctly calculating total heating demands while accurately maintaining indoor temperature setpoints.

![Annual Building Energy Performance](images/sample_building_energy_simulation_results.jpg)
*Figure 3: Annual Heating Load and Indoor Temperature Profile. The simulation successfully maintains the 20°C setpoint during winter and accurately captures free-floating behaviors in summer.*

## 🚧 Limitations & Future Work
* **Static Weather Data:** Currently uses hardcoded weather data for Mannheim; future iterations will dynamically update weather files based on the building's geographical location.
* **Geometry Simplification:** TEASER currently generates 'Shoebox' models based on area. Future updates aim to integrate advanced geometry parsing to capture complex architectural details.
* **Fixed Schedules:** Heating and occupancy profiles currently rely on standard archetypes rather than capturing dynamic, user-specific behaviors.
* **Specialized LLMs:** Future work includes fine-tuning open-source LLMs specifically on building physics datasets for even higher extraction accuracy.
* **Cloud Deployment:** Migration to a containerized cloud service to eliminate heavy local dependencies like OpenModelica and TEASER.
