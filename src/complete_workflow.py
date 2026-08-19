import pandas as pd
import requests
import json
import os
import time
import glob
import matplotlib.pyplot as plt
from teaser.project import Project
from teaser.logic.buildingobjects.buildingphysics.layer import Layer
from teaser.logic.buildingobjects.buildingphysics.material import Material
from teaser.logic.buildingobjects.buildingphysics.door import Door
import teaser.logic.utilities as utilities
from OMPython import OMCSessionZMQ
from fmpy import simulate_fmu

# --- CONFIGURATION ---
API_TOKEN = "use_your_api_key_here"
API_URL = "https://openwebui.uni-freiburg.de/api/v1/chat/completions"
MODEL_NAME = "o1-llmlb"
CSV_FILE = "name_of_csv_file_you_want_to_simulate.csv"
WEATHER_FILE = "DEU_BW_Mannheim_107290_TRY2010_12_Jahr_BBSR.mos"

# Simulation Configuration
SIM_CONFIG = {
    'stop_time': 31536000,  # 365 Days in seconds
    'step_size': 60,        # 60s step (required for solver stability)
    'var_heat': 'multizone.zone[1].heaterCooler.Heating.Q_flow',
    'var_temp': 'multizone.zone[1].ROM.volAir.T'
}

# ==============================================================================
# 1. DATA LOADING (Language Agnostic - Preserving Headers)
# ==============================================================================
def load_and_select_building():
    """
    Load CSV with any language headers. First 3 rows are metadata,
    data starts from row 4 (index 3).
    """
    # Load the RAW dataframe including headers to pass to LLM as context
    df_raw = pd.read_csv(CSV_FILE, header=None)
    
    # Extract the context block (Row 0=Names, 1=Units, 2=Types)
    context_str = df_raw.iloc[0:3].to_csv(header=False, index=False)
    
    # Now treat row 0 as header for easy selection logic
    df_structured = pd.read_csv(CSV_FILE, header=0)
    # The actual data starts at index 2 (row 4 in file, index 3 after header)
    df_buildings = df_structured.iloc[2:].copy()
    
    # Get column names dynamically (they're in the first column after stripping)
    columns = df_buildings.columns.tolist()
    first_col = columns[0]  # This will be used as building identifier
    
    # Filter out empty rows based on first column
    df_buildings = df_buildings[df_buildings[first_col].notna()]

    print(f"\nLoaded {len(df_buildings)} buildings.")
    print("-" * 80)
    
    # Display first 4 columns for selection (language agnostic)
    display_cols = columns[:min(4, len(columns))]
    header = " | ".join([f"{col[:15]:<15}" for col in display_cols])
    print(f"{'Idx':<4} | {header}")
    print("-" * 80)
    
    for idx, row in df_buildings.iterrows():
        display_values = " | ".join([f"{str(row[col])[:15]:<15}" for col in display_cols])
        print(f"{idx:<4} | {display_values}")
    print("-" * 80)

    while True:
        try:
            sel = int(input("Enter Index to simulate: "))
            if sel in df_buildings.index:
                # Return the data row AND the header context
                return df_buildings.loc[sel].to_dict(), context_str, columns
        except ValueError: 
            pass

# ==============================================================================
# 2. LLM EXTRACTION (Language Agnostic with Header Context)
# ==============================================================================
def get_building_dna(row_dict, context_str):
    """
    Sends Header Context + Selected Row to LLM.
    LLM will interpret column meanings regardless of language.
    """
    row_str = str(row_dict)
    
    system_prompt = (
        "You are an expert Building Physicist and a data analyst specializing in processing messy, real-world building datasets for simulation software."
        "Your core competency is extracting accurate, standardized parameters from inconsistent, multilingual, and often erroneous data sources."
        "### Core directoves and INSTRUCTIONS"
        "Your primary mission is to be robust and resilient. You will encounter data in German, misspelled words, inconsistent units (e.g., commas for decimals), and missing information."
        "You MUST use all available context, synonyms, and logical estimation to fulfill the request. If information is genuinely unavailable, you MUST use the specified defaults"
        "You will be provided with the HEADER rows (most likely in German) of a dataset (containing Names, Units, Types) and ONE data row representing a building.You must be able to interpret German technical terms"
        ".\n\n"
        
        "### TASK 1: ARCHETYPE PARAMS (Strict)\n"
        "Extract these exact keys for TEASER:\n"
        "- 'geometry_data': STRICTLY one of ['iwu_single_family_dwelling', 'bmvbs_office', 'bmvbs_institute'].\n"
        "   - Use 'iwu_single_family_dwelling' for residential/homes.\n"
        "   - Use 'bmvbs_office' for commercial/office buildings.\n"
        "   - Use 'bmvbs_institute' for university/lab/research buildings.\n"
        "- 'construction_data': 'iwu_heavy' or 'iwu_light'. Default to 'iwu_heavy' if unsure.\n"
        "- 'year_of_construction': Int. Should be between 1900 and 2026, If not provided estimate it from other information and if still not found default value is 1968\n"
        "- 'number_of_floors': Int. should be between 1 and 200\n"
        "- 'height_of_floors': Float. should be between 2 and 7, If missing the default value is 2.7\n"
        "- 'net_leased_area': Float (Total living/floor space).\n\n"
        
        "### TASK 2: PHYSICS (Priority: Renovated > Original)\n"
        "Look for U-Values. For all the paramters first try to find if a 'Renovation U-value' or retrofit U-values exists, if yes USE IT. "
        "If not, look for the original. Return null if values are not found or if they are out of provided range.\n"
        "- 'retrofit_year': Int (Year of last major renovation not just the rennovation of an element like window, roof etc. should be between 1950 and 2026, Return null if unknown).\n"
        "- 'wall_u': Float (W/m2K) (between 0.1 - 7.0) (e.g. 'Renovation of exterior wall U-value' or similar).\n"
        "- 'roof_u': Float (W/m2K) (between 0.1 - 7.0).\n"
        "- 'basement_u': Float (W/m2K) (between 0.1 - 7.0).\n"
        "- 'window_u': Float (W/m2K) (between 0.4 - 7.0).\n"
        "- 'door_u': Float (W/m2K)(between 0.3 - 7.0).\n"
        "- 'window_g': Float (0.0 - 1.0).\n"
        "- 'wall_area_net': Float (m2) -> Look for 'Wall surface without windows' or similar.\n"
        "- 'window_door_area_combined': Float (m2) -> Look for 'Door and window area'.\n"
        "- 'door_area': Float (m2) -> Look for 'Door surface'.\n"
        "- 'roof_area': Float (m2).\n"
        "- 'roof_tilt': Float (degrees).\n\n"
        
        "Return strictly JSON with keys 'archetype' and 'physics'."
    )

    user_content = f"### HEADERS (Context):\n{context_str}\n\n### DATA ROW:\n{row_str}"

    headers = {"Authorization": f"Bearer {API_TOKEN}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ],
        "temperature": 0.0,
        "response_format": {"type": "json_object"}
    }
    
    print("   > Querying LLM with full context (language-agnostic)...")
    for _ in range(3):
        try:
            resp = requests.post(API_URL, headers=headers, json=payload)
            resp.raise_for_status()
            return json.loads(resp.json()['choices'][0]['message']['content'])
        except Exception as e:
            print(f"   [Error] {e}")
            time.sleep(1)
    return None

# ==============================================================================
# 3. PHYSICS INJECTOR (Robust)
# ==============================================================================
def apply_physics(elements, u_target, element_type):
    """
    Applies U-value to elements. 
    Skipping if u_target is missing allows TEASER to use its defaults.
    """
    if not u_target or elements is None: return
    
    try:
        u_val = float(u_target)
        if u_val <= 0.01: return

        lambda_ins = 0.035
        # Conservative base resistance (R_base) map
        # Door R_base ~ 0.3 (poorly insulated panel)
        r_base_map = {"Wall": 0.5, "Roof": 0.3, "Floor": 0.4, "Door": 0.3}
        r_base = r_base_map.get(element_type, 0.5)

        r_req = (1.0 / u_val) - r_base
        if r_req < 0.005: r_req = 0.005
        
        thickness = r_req * lambda_ins
        
        for elem in elements:
            # Clear existing layers for Doors to avoid duplication/errors
            if element_type == "Door": 
                elem.layers = [] 

            layer = Layer(parent=elem, id=0)
            layer.thickness = thickness
            
            mat = Material(layer)
            mat.name = f"Auto_{element_type}_ISO"
            mat.density = 20.0
            mat.thermal_conduc = lambda_ins
            mat.heat_capac = 1400.0
            layer.material = mat
            
    except Exception as e: 
        print(f"   [Warning] Physics Application Failed for {element_type}: {e}")

# ==============================================================================
# 4. MAIN BUILDER (Language Agnostic)
# ==============================================================================
def build_model(row_data, context_str, columns):
    """
    Build TEASER model using language-agnostic data extraction.
    Uses first column as building identifier.
    """
    # Use first column value as building ID (works in any language)
    first_col = columns[0]
    bldg_id = str(row_data.get(first_col, 'Unknown')).replace(',', '').replace(' ', '_')
    
    # 1. LLM Extraction (Language Agnostic)
    data = get_building_dna(row_dict=row_data, context_str=context_str)
    if not data: return None

    arch = data['archetype']
    phys = data['physics']

    # --- VERIFICATION DISPLAY (No Pause) ---
    print("\n" + "="*50)
    print(f"      EXTRACTED PARAMETERS (Bldg {bldg_id})")
    print("="*50)
    print(f"[ARCHETYPE]")
    print(f"  Geometry:      {arch.get('geometry_data')}")
    print(f"  Construction:  {arch.get('construction_data')}")
    print(f"  Year:          {arch.get('year_of_construction')}")
    print(f"  Floors:        {arch.get('number_of_floors')}")
    print(f"  Floor height:  {arch.get('height_of_floors')}")
    print(f"  Area (m2):     {arch.get('net_leased_area')}")
    print(f"[PHYSICS]")
    print(f"\n[PHYSICS - U-Values (W/m2K)]")
    if phys.get('retrofit_year'): print(f"  Retrofit Year: {phys['retrofit_year']}")
    if phys.get('wall_u'): print(f"  Wall U:        {phys['wall_u']}")
    if phys.get('roof_u'): print(f"  Roof U:        {phys['roof_u']}")
    if phys.get('window_u'): print(f"  Window U:      {phys['window_u']}")
    if phys.get('basement_u'): print(f"  Floor U:       {phys['basement_u']}")
    if phys.get('door_u'): print(f"  Door U:        {phys['door_u']}")

    print(f"\n[GEOMETRY (m2)]")
    if phys.get('wall_area_net'): print(f"  Net Wall Area: {phys['wall_area_net']}")
    combined = phys.get('window_door_area_combined') or phys.get('window_area_total')
    if combined: print(f"  Win/Door Area: {combined}")
    if phys.get('roof_area'): print(f"  Roof Area:     {phys['roof_area']}")
    print("="*50)
    
    print("   > Auto-Generating Model...\n")

    # 2. Instantiate TEASER Project
    prj = Project()
    prj.name = f"Project_{bldg_id}"

    # 3. Add Building
    geo = arch['geometry_data']
    bldg_args = {
        "geometry_data": geo,
        "name": f"Bldg_{bldg_id}",
        "year_of_construction": arch['year_of_construction'],
        "number_of_floors": arch['number_of_floors'],
        "height_of_floors": arch['height_of_floors'],
        "net_leased_area": arch['net_leased_area'],
        "construction_data": arch['construction_data']
    }

    if geo == 'iwu_single_family_dwelling':
        prj.add_residential(**bldg_args)
    else:
        prj.add_non_residential(**bldg_args)

    # 4. Inject Physics
    zone = prj.buildings[0].thermal_zones[0]
    
    # Standard older buildings leak ~0.8 1/h. Renovated ~0.4 1/h.
    # We force a tighter envelope to prevent massive ventilation losses.
    print("   [Logic] optimizing Infiltration Rate to 0.4 1/h")
    zone.infiltration_rate = 0.4

    # If we lack specific U-values, check if we have a retrofit year.
    # This prevents the model from falling back to 1950s physics.
    has_specific_physics = (phys.get('wall_u') or phys.get('roof_u') or phys.get('window_u'))
    
    if not has_specific_physics and phys.get('retrofit_year'):
        year = int(phys['retrofit_year'])
        print(f"   [Logic] No specific U-values. Applying General Retrofit (Year {year})...")
        prj.retrofit_all_buildings(year_of_retrofit=year)

    # --- Walls ---
    if phys.get('wall_u'): apply_physics(zone.outer_walls, phys['wall_u'], "Wall")
    if phys.get('wall_area_net'):
        try:
            val = float(phys['wall_area_net']) / len(zone.outer_walls)
            for w in zone.outer_walls: w.area = val
        except: pass

    # --- Roofs ---
    if phys.get('roof_u'): apply_physics(zone.rooftops, phys['roof_u'], "Roof")
    if phys.get('roof_area'):
        try:
            val = float(phys['roof_area']) / len(zone.rooftops)
            for r in zone.rooftops: r.area = val
        except: pass
    if phys.get('roof_tilt'):
        try:
            for r in zone.rooftops: r.tilt = float(phys['roof_tilt'])
        except: pass

    # --- Basement ---
    if phys.get('basement_u'): apply_physics(zone.ground_floors, phys['basement_u'], "Floor")

    # --- DOORS (ROBUST HANDLER) ---
    door_area_val = phys.get('door_area')
    door_u_val = phys.get('door_u')
    
    # If explicit door area is present, we MUST ensure a valid door object exists
    if door_area_val and float(door_area_val) > 0:
        if not zone.doors: 
            # Explicitly create Door if missing
            Door(parent=zone)
            
        # Apply Area
        try:
            d_area = float(door_area_val)
            for d in zone.doors: 
                d.area = d_area / len(zone.doors)
        except: pass
            
        # Apply Physics (CRITICAL SAFETY)
        # We try to use the extracted U-value. 
        # If it's missing, we MUST force a default to prevent ZeroDivisionError.
        if door_u_val:
            apply_physics(zone.doors, door_u_val, "Door")
        else:
            apply_physics(zone.doors, 2.0, "Door")

    # --- Windows ---
    combined_area = phys.get('window_door_area_combined')
    win_area_total = phys.get('window_area_total')
    
    net_win_area = 0.0
    try:
        if combined_area:
            d_deduct = float(door_area_val) if door_area_val else 0.0
            net_win_area = max(0.0, float(combined_area) - d_deduct)
        elif win_area_total:
            net_win_area = float(win_area_total)
    except: pass

    for w in zone.windows:
        if net_win_area > 0: 
            w.area = net_win_area / len(zone.windows)
        
        if phys.get('window_g'): 
            w.g_value = float(phys['window_g'])
            
        if phys.get('window_u'):
            try:
                u = float(phys['window_u'])
                if u < 0.8: w.window_type = "Passivhaus_Fenster"
                elif u < 1.4: w.window_type = "Kunststofffenster, Isolierverglasung"
                else: w.window_type = "Alu- oder Stahlfenster, Isolierverglasung"
            except: pass

    # 5. Export
    prj.used_library_calc = 'AixLib'
    prj.number_of_elements_calc = 2
    prj.weather_file_path = utilities.get_full_path(
            os.path.join("data", "input", "inputdata", "weatherdata", WEATHER_FILE)
    )
    
    prj.calc_all_buildings()
    out_path = os.path.join("modelica_output", f"Bldg_{bldg_id}")
    prj.export_aixlib(internal_id=None, path=out_path, report=True)
    print(f"\n[SUCCESS] Model generated: {out_path}")
    
    # Return the building ID for FMU generation
    return bldg_id

# ==============================================================================
# 5. FMU EXPORT
# ==============================================================================
def export_to_fmu(bldg_id):
    """
    Exports the generated Modelica model to FMU format.
    """

    # Automatically construct paths based on building ID
    project_dir = os.path.abspath(os.path.join("modelica_output", f"Bldg_{bldg_id}", f"Project_{bldg_id}"))
    model_name = f"Project_{bldg_id}.Bldg_{bldg_id}.Bldg_{bldg_id}"
    
    print(f"\n{'='*60}")
    print(f"--- Starting FMU Export for Building {bldg_id} ---")
    print(f"{'='*60}")
    
    try:
        omc = OMCSessionZMQ()
        omc.sendExpression("clear()")
    except Exception as e:
        print(f"Error connecting to OMC: {e}")
        return None

    # 1. Load Libraries & Project
    if not omc.sendExpression("loadModel(Modelica)"): print("Warning: Modelica not loaded")
    if not omc.sendExpression("loadModel(AixLib)"):   print("Warning: AixLib not loaded")

    package_file = os.path.join(project_dir, "package.mo").replace("\\", "/")
    print(f"Loading project: {package_file}")
    if not omc.sendExpression(f'loadFile("{package_file}")'):
        print("Error loading project.")
        return None

    # 2. Build FMU
    print("Building FMU (Output will be in current script directory)...")
    cmd = f'buildModelFMU({model_name}, version="2.0", fmuType="cs")'
    fmu_path_raw = omc.sendExpression(cmd)

    if fmu_path_raw and not fmu_path_raw.startswith("Error"):
        print(f"\n{'='*60}")
        print(f"SUCCESS! FMU Generated: {fmu_path_raw}")
        print(f"{'='*60}\n")
        return fmu_path_raw
    else:
        print("\nFMU Export Failed.")
        print("OMC Error:", omc.sendExpression("getErrorString()"))
        return None

# ==============================================================================
# 6. SIMULATION & RESULTS
# ==============================================================================
def run_and_plot(bldg_id, fmu_filename):
    """
    Runs FMU simulation and generates performance plots.
    """
    cfg = SIM_CONFIG.copy()
    cfg['fmu_filename'] = fmu_filename
    cfg['plot_filename'] = f'Building_{bldg_id}_Performance.png'
    
    print(f"\n{'='*60}")
    print(f"--- Simulating: {cfg['fmu_filename']} ---")
    print(f"{'='*60}")
    print(f"Duration: {cfg['stop_time']/86400:.0f} days | Step: {cfg['step_size']}s")
    
    # A. Run Simulation
    try:
        results = simulate_fmu(
            filename=cfg['fmu_filename'],
            start_time=0.0,
            stop_time=cfg['stop_time'],
            step_size=cfg['step_size'],
            output_interval=cfg['step_size'], 
            output=[cfg['var_heat'], cfg['var_temp']], 
            fmi_type='CoSimulation' 
        )
    except Exception as e:
        print(f"\nCRITICAL ERROR: {e}")
        return

    # B. Process Data
    df = pd.DataFrame(results)
    
    # Unit Conversions
    df['time_days'] = df['time'] / 86400
    df['Heat_kW']   = df[cfg['var_heat']] / 1000
    df['Temp_C']    = df[cfg['var_temp']] - 273.15

    # Calculate Total Energy (Sum of all 60s steps)
    # .clip(lower=0) ensures we ignore negative cooling values if present
    total_energy_kWh = (df[cfg['var_heat']].clip(lower=0) * cfg['step_size']).sum() / 3.6e6
    
    print(f"\nRESULT:")
    print(f"Total Annual Heat Demand: {total_energy_kWh:,.0f} kWh")

    # C. Plotting (Raw/Hourly Style)
    # We take every 60th point (Hourly) to keep the 'jagged' detail 
    # but prevent the graph from becoming too heavy/slow.
    df_plot = df.iloc[::60, :].copy()
    
    fig, ax1 = plt.subplots(figsize=(12, 6))

    # Axis 1: Heating (Red Line)
    color_heat = 'tab:red'
    ax1.set_xlabel('Time (Days)')
    ax1.set_ylabel('Heating Power (kW)', color=color_heat, fontweight='bold')
    ax1.plot(df_plot['time_days'], df_plot['Heat_kW'], color=color_heat, linewidth=0.5, label='Heating')
    ax1.tick_params(axis='y', labelcolor=color_heat)
    
    # Axis 2: Temperature (Blue Line)
    ax2 = ax1.twinx()
    color_temp = 'tab:blue'
    ax2.set_ylabel('Indoor Temp (°C)', color=color_temp, fontweight='bold')
    ax2.plot(df_plot['time_days'], df_plot['Temp_C'], color=color_temp, linewidth=0.6, alpha=0.8, label='Temp')
    ax2.tick_params(axis='y', labelcolor=color_temp)
    
    # Formatting
    ax2.set_ylim(10, 35) # Focus on comfort range
    ax2.axhline(y=21, color='green', linestyle='--', alpha=0.5, linewidth=1, label='Setpoint')
    
    plt.title(f"Annual Performance: Building {bldg_id}\nTotal Demand: {total_energy_kWh:,.0f} kWh")
    ax1.grid(True, alpha=0.3)
    ax1.set_xlim(0, 365)
    
    plt.tight_layout()
    plt.savefig(cfg['plot_filename'], dpi=300)
    print(f"Plot saved as: {cfg['plot_filename']}")
    plt.show()

# ==============================================================================
# 7. MAIN PIPELINE
# ==============================================================================
if __name__ == "__main__":
    print("\n" + "="*80)
    print(" "*15 + "Complete CSV to Simulation Pipeline")
    print(" "*12 + "(Language-Agnostic Version)")
    print("="*80)
    
    # Step 1: Load CSV and select building (language agnostic)
    row, ctx, cols = load_and_select_building()
    if not row:
        print("No building selected. Exiting.")
        exit()
    
    # Step 2: Generate Modelica model
    bldg_id = build_model(row, ctx, cols)
    if not bldg_id:
        print("Model generation failed. Exiting.")
        exit()
    
    # Step 3: Export to FMU
    fmu_path = export_to_fmu(bldg_id)
    if not fmu_path:
        print("FMU export failed. Exiting.")
        exit()
    
    # Step 4: Run simulation and generate results
    run_and_plot(bldg_id, fmu_path)
    
    print("\n" + "="*80)
    print(" "*20 + "🎉 The entire workflow was successfully executed 🎉")
    print("="*80)
