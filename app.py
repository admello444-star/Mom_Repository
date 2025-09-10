from flask import Flask, render_template, request
import json
import plotly.graph_objects as go
import numpy as np

app = Flask(__name__)

# --- CORE FUNCTIONS (No changes from previous step) ---

def get_volume_cc(v1_input):
    volume_map = {"V1-1": 200, "V1-2": 450, "V1-3": 750, "V1-4": 1250, "V1-5": 1800}
    return volume_map.get(v1_input, 0)

def calculate_weight_g(volume_cc):
    return volume_cc * 0.9

def calculate_weight_oz(weight_g):
    return weight_g * 0.035274

def get_bra_recommendations(data):
    recommendations, fit_considerations = set(), set()
    v2_spacing = data.get('v2_spacing')
    if v2_spacing in ["V2-Close Set", "V2-Monoboob"]:
        recommendations.add("Plunge Bras")
        fit_considerations.add("A plunge style will help avoid the center gore digging in or floating.")

    p_key = 'p_projection'
    v3_key = 'v3_type'
    if data.get('v3_type') == 'V3-Asymmetric':
        # Use left breast for primary recommendation logic
        p_key, v3_key = 'p_projection_left', 'v3_type_left'

    p_projection, v3_type = data.get(p_key), data.get(v3_key)

    if p_projection == "P-1":
        recommendations.add("Balconette Bras"); recommendations.add("Demi-Cup Bras")
        fit_considerations.add("Shallow shapes benefit from cups that don't expect much forward projection.")
    if p_projection == "P-3":
        recommendations.add("Bras with Deep Cups"); recommendations.add("Bras with Strong Side Support")
        fit_considerations.add("Projected shapes need deep cups to avoid spillage.")

    if v3_type in ["V3-Tear Drop", "V3-Bell"] or data.get('v3_type_right') in ["V3-Tear Drop", "V3-Bell"]:
        recommendations.add("Full-Cup Bras"); recommendations.add("Balconette Bras")
        fit_considerations.add("Look for cups with room at the bottom to accommodate fullness.")

    if v2_spacing == "V2-Wide Set":
        fit_considerations.add("Ensure the bra gore lies flat against the sternum and is not too narrow.")
    return list(recommendations), list(fit_considerations)

def estimate_traditional_size(band_size, volume_cc):
    if not band_size or not volume_cc: return "N/A"
    cup_sizes = [
        (200, "A"), (350, "B"), (500, "C"), (650, "D"), (800, "DD/E"),
        (1000, "DDD/F"), (1200, "G"), (1400, "H"), (1600, "I"), (1800, "J")
    ]
    closest_cup = min(cup_sizes, key=lambda x: abs(x[0] - volume_cc))
    return f"{band_size}{closest_cup[1]} (US)"

# --- REFINED 3D PLOTTING ---

def generate_3d_plot(data):
    fig = go.Figure()

    # --- Torso ---
    torso_z = np.linspace(-10, 5, 50)
    torso_theta = np.linspace(0, 2 * np.pi, 50)
    torso_z, torso_theta = np.meshgrid(torso_z, torso_theta)
    torso_x = 4 * np.cos(torso_theta)
    torso_y = 4 * np.sin(torso_theta)
    fig.add_trace(go.Surface(x=torso_x, y=torso_y, z=torso_z, colorscale='gray', showscale=False, opacity=0.3))

    # --- Breast Generation ---
    def create_breast_trace(volume_cc, p, spacing_offset, v3):
        # Refined scaling: radius is proportional to cube root of volume
        # The constant is chosen empirically to make the visualization look reasonable
        radius = 0.5 * (volume_cc ** (1/3))

        projection_map = {"P-1": 0.7, "P-2": 1.0, "P-3": 1.3}
        projection_factor = projection_map.get(p, 1.0)

        u = np.linspace(0, 2 * np.pi, 50)
        v = np.linspace(0, np.pi / 2, 50) # Hemisphere

        # Parametric equations for different shapes
        if v3 == "V3-Cone":
            u_cone = np.linspace(0, 2*np.pi, 50)
            z_cone = np.linspace(0, radius, 50)
            uc, zc = np.meshgrid(u_cone, z_cone)
            r_cone = radius - zc
            x = r_cone * np.cos(uc)
            y = r_cone * np.sin(uc) * projection_factor
            z = zc
        elif v3 in ["V3-Tear Drop", "V3-Bell"]:
            # Model as a sphere pulled down by gravity
            x_base = np.outer(np.cos(u), np.sin(v))
            y_base = np.outer(np.sin(u), np.sin(v))
            z_base = np.outer(np.ones_like(u), np.cos(v))
            # Gravity effect: pull z down, more at the bottom
            gravity_factor = (1 - 0.4 * z_base**2) if v3 == "V3-Tear Drop" else (1 - 0.8 * z_base**2)
            x = radius * x_base
            y = radius * y_base * projection_factor
            z = radius * z_base * gravity_factor
        else: # V3-Round (default)
            x = radius * np.outer(np.cos(u), np.sin(v))
            y = radius * np.outer(np.sin(u), np.sin(v)) * projection_factor
            z = radius * np.outer(np.ones_like(u), np.cos(v))

        y += spacing_offset
        return go.Surface(x=x, y=y, z=z, colorscale='pink', showscale=False, cmin=0, cmax=1)

    v2 = data.get('v2_spacing', 'V2-Average Set')
    spacing_map = {"V2-Close Set": 1.5, "V2-Average Set": 2.5, "V2-Wide Set": 3.5, "V2-Monoboob": 0.5}
    spacing = spacing_map.get(v2, 2.5)

    if data.get('v3_type') == 'V3-Asymmetric':
        vol_left = get_volume_cc(data['v1_volume_left'])
        vol_right = get_volume_cc(data['v1_volume_right'])
        fig.add_trace(create_breast_trace(vol_left, data['p_projection_left'], -spacing, data['v3_type_left']))
        fig.add_trace(create_breast_trace(vol_right, data['p_projection_right'], spacing, data['v3_type_right']))
    else: # Symmetric
        volume_cc = get_volume_cc(data['v1_volume'])
        trace_left = create_breast_trace(volume_cc, data['p_projection'], -spacing, data['v3_type'])
        trace_right = create_breast_trace(volume_cc, data['p_projection'], spacing, data['v3_type'])
        fig.add_trace(trace_left)
        fig.add_trace(trace_right)

    fig.update_layout(title_text='3D Visualization', scene=dict(aspectmode='data', camera=dict(eye=dict(x=20, y=0, z=0))))
    return fig.to_html(full_html=False, include_plotlyjs='cdn')

# --- FLASK ROUTES (No changes from previous step) ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/calculate', methods=['POST'])
def calculate():
    data = request.form
    band_size = data.get('band_size')
    context = {"summary": {}, "quantitative_data": {}, "insights": {}, "plot_html": ""}

    if data.get('v3_type') == 'V3-Asymmetric':
        full_code = f"V1(L/R): {data['v1_volume_left']}/{data['v1_volume_right']}, V2: {data['v2_spacing']}, V3: Asymmetric, P(L/R): {data['p_projection_left']}/{data['p_projection_right']}"
        vol_left, vol_right = get_volume_cc(data['v1_volume_left']), get_volume_cc(data['v1_volume_right'])
        w_left_g, w_right_g = calculate_weight_g(vol_left), calculate_weight_g(vol_right)
        context["quantitative_data"] = {
            "Volume (Left)": f"{vol_left} cc", "Volume (Right)": f"{vol_right} cc",
            "Total Volume": f"{vol_left + vol_right} cc",
            "Weight (Left)": f"{w_left_g:.1f} g ({calculate_weight_oz(w_left_g):.1f} oz)",
            "Weight (Right)": f"{w_right_g:.1f} g ({calculate_weight_oz(w_right_g):.1f} oz)",
            "Est. Size (Left)": estimate_traditional_size(band_size, vol_left),
            "Est. Size (Right)": estimate_traditional_size(band_size, vol_right),
        }
    else: # Symmetric
        full_code = f"V1: {data['v1_volume']}, V2: {data['v2_spacing']}, V3: {data['v3_type']}, P: {data['p_projection']}"
        volume_cc = get_volume_cc(data['v1_volume'])
        weight_g = calculate_weight_g(volume_cc)
        context["quantitative_data"] = {
            "Volume per Breast": f"{volume_cc} cc",
            "Total Volume": f"{volume_cc * 2} cc",
            "Weight per Breast": f"{weight_g:.1f} g ({calculate_weight_oz(weight_g):.1f} oz)",
            "Estimated Traditional Size": estimate_traditional_size(band_size, volume_cc),
        }
    context["summary"]["full_code"] = full_code
    recommendations, fit_considerations = get_bra_recommendations(data)
    context["insights"]["bra_recommendations"] = recommendations
    context["insights"]["fit_considerations"] = fit_considerations
    context["plot_html"] = generate_3d_plot(data)
    return render_template('results.html', **context)

if __name__ == '__main__':
    app.run(debug=True)
