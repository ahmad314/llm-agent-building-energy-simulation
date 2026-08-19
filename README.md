# AI and LLM-Agent Workflows for Next-Generation Building Energy Simulation

**Authors:** Ahmed Ayad, Ahmad Raza, Asgar Gurbanov  
**Supervised by:** Dr.-Ing. Andreas Velte-Schäfer  
**Institution:** University of Freiburg, INATECH

## Project Overview
Building energy simulations rely on numerous input parameters. However, real-world data is often inaccurate, incomplete, or inconsistent. Manual extraction and simulation of this data is time-consuming, error-prone, and not scalable for large building stocks, limiting the efficiency and reliability of simulations for refurbishment and climate-neutral planning. 

This project introduces a robust, automated workflow that extracts parameters, runs energy simulations, and calculates the annual energy demand of a given building using Large Language Models (LLMs) as a semantic interpretation layer.

## LLM as a Semantic Interpretation Layer
Instead of relying on fixed column names or rigid parsers, the LLM acts as an intelligent bridge between messy CSV data and the TEASER building simulation tool. 
* It interprets multilingual headers (e.g., German/English), inconsistent formatting, and missing information.
* It automatically maps disparate terms (like "Außenwand U-Wert (saniert)" or "U-value external wall retrofit") to the correct standardized parameters.
* It utilizes a "Hierarchy of Truth" to prioritize data: Renovated Values > Original Values > Default Fallbacks (TEASER).

## End-to-End Pipeline Architecture
The automated workflow is built in Python and executes the following steps:
1. **Data Ingestion:** Loads heterogeneous building data from a CSV file.
2. **LLM Extraction:** An LLM processes the structured data and extracts mandatory archetype parameters and physical envelope constraints into a clean JSON format. 
3. **TEASER Integration:** The Python-based TEASER library automatically generates a building energy model based on the extracted parameters.
4. **OpenModelica Compilation:** The generated model is compiled using OpenModelica and exported as a Functional Mock-up Unit (FMU).
5. **Simulation & Results:** The FMU is simulated using `FMPy` to produce time-resolved results, including annual heating demand and indoor air temperature profiles.

## Quick Start
Please refer to the [SETUP.md](SETUP.md) file for detailed instructions on installing OpenModelica, the AixLib library, and the required Python dependencies.

**Running the Pipeline:**
1. Configure your API token in `src/complete_workflow.py`.
2. Place your target CSV file in the directory.
3. Run the script:
   ```bash
   python src/complete_workflow.py
