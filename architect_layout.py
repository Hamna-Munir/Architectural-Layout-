# app.py
import streamlit as st
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import random
from io import BytesIO

st.set_page_config(layout="wide", page_title="Grid-based Architectural Layout")

st.title("Architectural Layout — Grid-based Generator (Streamlit)")

# --------- Sidebar inputs (mirrors screenshot) ----------
with st.sidebar:
    st.header("Inputs")

    PLOT_WIDTH = st.number_input("Plot width (m)", value=14.0, min_value=1.0, step=0.5)
    PLOT_DEPTH = st.number_input("Plot depth (m)", value=24.0, min_value=1.0, step=0.5)

    front_setback = st.number_input("Front setback (m)", value=4.5, min_value=0.0, step=0.1)
    rear_setback = st.number_input("Rear setback (m)", value=3.0, min_value=0.0, step=0.1)
    left_setback = st.number_input("Left setback (m)", value=2.0, min_value=0.0, step=0.1)
    right_setback = st.number_input("Right setback (m)", value=2.0, min_value=0.0, step=0.1)

    front_band_depth = st.number_input("Front band depth (m)", value=7.2, min_value=0.0, step=0.1)
    rear_band_depth = st.number_input("Rear band depth (m)", value=9.0, min_value=0.0, step=0.1)

    corridor_width = st.number_input("Corridor width (m)", value=1.2, min_value=0.5, step=0.1)
    grid_snap_cm = st.number_input("Grid snap (cm)", value=25, min_value=5, step=5)

    coverage_pct = st.slider("Coverage % target", min_value=10, max_value=100, value=91)

    st.markdown("---")
    st.subheader("Car porch")
    car_w = st.number_input("Width (m)", value=3.2, min_value=1.0, step=0.1)
    car_d = st.number_input("Depth (m)", value=5.5, min_value=1.0, step=0.1)

    st.markdown("---")
    st.subheader("Rooms (min areas m² or dims)")
    # We'll accept min area per room and count for bedrooms
    drawing_area = st.number_input("Drawing (m²)", value=18.0, min_value=1.0, step=0.5)
    stair_w = st.number_input("Stair width (m)", value=2.2, min_value=0.5, step=0.1)
    stair_h = st.number_input("Stair height (m)", value=3.9, min_value=0.5, step=0.1)

    lounge_area = st.number_input("Lounge (m²)", value=20.0, min_value=1.0, step=0.5)
    dining_area = st.number_input("Dining (m²)", value=12.0, min_value=1.0, step=0.5)
    kitchen_area = st.number_input("Kitchen (m²)", value=10.0, min_value=1.0, step=0.5)
    laundry_area = st.number_input("Laundry (m²)", value=5.0, min_value=0.5, step=0.5)

    bedroom_area = st.number_input("Bedroom (m²) (min)", value=12.0, min_value=4.0, step=0.5)
    bedrooms_count = st.number_input("Bedrooms count", value=3, min_value=1, step=1)

    bath_area = st.number_input("Bath (m²)", value=4.0, min_value=1.0, step=0.5)
    dress_area = st.number_input("Dress (m²)", value=3.5, min_value=0.5, step=0.5)

    st.markdown("---")
    attempts = st.number_input("Solver attempts (higher = better packing)", value=200, min_value=10, max_value=5000, step=10)

    generate_btn = st.button("Generate")

# --------- Utility functions ----------
def to_grid(meters, snap_cm):
    # grid cell side in meters
    cell = snap_cm / 100.0
    return int(round(meters / cell)), cell

def area_to_dims(area, aspect_ratio=1.25):
    # approximate width and height given area and an aspect ratio
    w = (area * aspect_ratio) ** 0.5
    h = area / w
    return w, h

def can_place(grid, x, y, w, h):
    H, W = grid.shape
    if x < 0 or y < 0 or x + w > W or y + h > H:
        return False
    block = grid[y:y+h, x:x+w]
    return np.all(block == "")

def place_on_grid(grid, x, y, w, h, name):
    grid[y:y+h, x:x+w] = name

def calc_coverage(placed, cell_area, plot_area_m2):
    built_m2 = 0.0
    for item in placed.values():
        w_m = item['w'] * item['cell']
        h_m = item['h'] * item['cell']
        built_m2 += w_m * h_m
    return built_m2, built_m2 / plot_area_m2 * 100.0

# --------- Main generator ----------
if generate_btn:
    # Compute grid resolution
    snap_cm = int(grid_snap_cm)
    grid_w_cells, cell_m = to_grid(PLOT_WIDTH, snap_cm)
    grid_h_cells, _ = to_grid(PLOT_DEPTH, snap_cm)
    plot_area_m2 = PLOT_WIDTH * PLOT_DEPTH

    # define buildable area inside setbacks
    left_margin_cells, _ = to_grid(left_setback, snap_cm)
    right_margin_cells, _ = to_grid(right_setback, snap_cm)
    front_margin_cells, _ = to_grid(front_setback, snap_cm)
    rear_margin_cells, _ = to_grid(rear_setback, snap_cm)

    build_x0 = left_margin_cells
    build_y0 = front_margin_cells
    build_w = grid_w_cells - left_margin_cells - right_margin_cells
    build_h = grid_h_cells - front_margin_cells - rear_margin_cells

    if build_w <= 0 or build_h <= 0:
        st.error("Setbacks too large: non-buildable area.")
        st.stop()

    st.write(f"Buildable grid: {build_w} x {build_h} cells (cell = {cell_m:.2f} m)")

    # Prepare room list (name -> target dims in meters -> convert to cells)
    rooms_spec = []

    # fixed explicit rooms based on inputs
    rooms_spec.append(("Car Porch", car_w, car_d))
    dw, dh = area_to_dims(drawing_area, aspect_ratio=1.2)
    rooms_spec.append(("Drawing", dw, dh))
    rooms_spec.append(("Stair", stair_w, stair_h))
    lw, lh = area_to_dims(lounge_area, aspect_ratio=1.2)
    rooms_spec.append(("Lounge", lw, lh))
    rw, rh = area_to_dims(dining_area, aspect_ratio=1.2)
    rooms_spec.append(("Dining", rw, rh))
    kw, kh = area_to_dims(kitchen_area, aspect_ratio=1.3)
    rooms_spec.append(("Kitchen", kw, kh))
    laund_w, laund_h = area_to_dims(laundry_area, aspect_ratio=1.5)
    rooms_spec.append(("Laundry", laund_w, laund_h))

    for i in range(1, bedrooms_count+1):
        bw, bh = area_to_dims(bedroom_area, aspect_ratio=1.2)
        rooms_spec.append((f"Bedroom{i}", bw, bh))

    bwath, bhath = area_to_dims(bath_area, aspect_ratio=1.4)
    rooms_spec.append(("Bath", bwath, bhath))
    bdw, bdh = area_to_dims(dress_area, aspect_ratio=1.6)
    rooms_spec.append(("Dress", bdw, bdh))

    # Convert room dims to integer cell counts (minimum 1)
    rooms_cells = []
    for name, wm, hm in rooms_spec:
        wc = max(1, int(round(wm / cell_m)))
        hc = max(1, int(round(hm / cell_m)))
        rooms_cells.append((name, wc, hc, cell_m))

    target_coverage = coverage_pct

    best_layout = None
    best_coverage = 0.0

    # Quick helper to attempt a single packing
    def attempt_pack(seed=None):
        rng = random.Random(seed)
        grid = np.full((build_h, build_w), "", dtype='<U20')  # empty string = free
        placed = {}
        order = list(range(len(rooms_cells)))
        rng.shuffle(order)

        # Greedy placement algorithm: try every cell top->bottom left->right or randomized
        for idx in order:
            name, wc, hc, cell = rooms_cells[idx]
            placed_flag = False
            # attempt different orientation flips too
            orientations = [(wc, hc)]
            if wc != hc:
                orientations.append((hc, wc))

            # Randomize candidate positions to avoid deterministic packing
            candidate_positions = [(x,y) for y in range(build_h) for x in range(build_w)]
            rng.shuffle(candidate_positions)

            for (w_try, h_try) in orientations:
                for (x_try, y_try) in candidate_positions:
                    if can_place(grid, x_try, y_try, w_try, h_try):
                        place_on_grid(grid, x_try, y_try, w_try, h_try, name)
                        placed[name] = {"x": x_try, "y": y_try, "w": w_try, "h": h_try, "cell": cell}
                        placed_flag = True
                        break
                if placed_flag:
                    break
            # if not placed, skip (later layouts may still be ok)
        # Create a corridor connecting bedrooms (if any placed)
        bed_positions = [p for n,p in placed.items() if n.startswith("Bedroom")]
        if len(bed_positions) >= 1:
            # choose a column (x) near middle to place corridor
            xs = [p['x'] + p['w'] // 2 for p in bed_positions]
            corridor_col = int(round(sum(xs) / len(xs)))
            corridor_w_cells = max(1, int(round(corridor_width / cell_m)))
            # try place corridor as vertical strip within build area centered at corridor_col
            cx = max(0, min(build_w - corridor_w_cells, corridor_col - corridor_w_cells//2))
            for y in range(build_h):
                # mark corridor if empty
                block = grid[y:y+1, cx:cx+corridor_w_cells]
                # We allow corridor to overwrite only empty cells
                for yy in range(y, y+1):
                    for xx in range(cx, cx+corridor_w_cells):
                        if grid[yy,xx] == "":
                            grid[yy,xx] = "Corridor"
            placed["Corridor"] = {"x": cx, "y": 0, "w": corridor_w_cells, "h": build_h, "cell": cell}
        # compute coverage
        built_m2, cov = calc_coverage(placed, cell, plot_area_m2)
        return placed, grid, cov

    # Run many attempts to find decent packing
    for i in range(int(attempts)):
        placed_try, grid_try, cov_try = attempt_pack(seed=i*7 + 13)
        if cov_try > best_coverage:
            best_coverage = cov_try
            best_layout = (placed_try, grid_try, cov_try)
        # Stop early if we reached or exceeded target coverage
        if best_coverage >= target_coverage:
            break

    if best_layout is None:
        st.error("Solver failed to produce a layout.")
        st.stop()

    placed, grid_result, cov = best_layout
    built_m2, cov_actual = calc_coverage(placed, cell_m, plot_area_m2)

    st.subheader("Result")
    st.write(f"Built area ≈ {built_m2:.1f} m² — Coverage = {cov_actual:.1f}% (target {target_coverage}%)")
    st.write(f"Placed rooms: {list(placed.keys())}")

    # ------------ Visualization ------------
    fig_w = 6
    fig_h = 10
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, build_w)
    ax.set_ylim(0, build_h)
    ax.invert_yaxis()
    ax.set_aspect("equal")
    ax.set_title("Generated Layout (inside setbacks)")
    # draw build boundary
    rect_build = patches.Rectangle((0, 0), build_w, build_h, linewidth=1.5, edgecolor="gray", facecolor="whitesmoke", alpha=0.03)
    ax.add_patch(rect_build)

    # Color map for rooms
    palette = [
        "#4CC9F0", "#4361EE", "#3A0CA3", "#7209B7", "#F72585",
        "#55a630", "#f8961e", "#f94144", "#577590", "#6a4c93", "#ffd166"
    ]
    cmap = {}
    idx = 0
    for name, d in placed.items():
        cmap[name] = palette[idx % len(palette)]
        idx += 1

    # Draw grid cells lightly for guidance
    for x in range(build_w + 1):
        ax.plot([x, x], [0, build_h], color='lightgray', linewidth=0.25)
    for y in range(build_h + 1):
        ax.plot([0, build_w], [y, y], color='lightgray', linewidth=0.25)

    # Draw rooms (in build coordinates)
    for name, d in placed.items():
        x = d['x']
        y = d['y']
        w = d['w']
        h = d['h']
        color = cmap.get(name, "#cccccc")
        rect = patches.Rectangle((x, y), w, h, linewidth=1.2, edgecolor="k", facecolor=color, alpha=0.6)
        ax.add_patch(rect)
        # label with name and approx dims
        w_m = w * cell_m
        h_m = h * cell_m
        ax.text(x + w/2, y + h/2, f"{name}\n{w_m:.1f}×{h_m:.1f} m", ha='center', va='center', fontsize=8)

    ax.set_xticks([])
    ax.set_yticks([])
    st.pyplot(fig)

    # Export PNG
    buf = BytesIO()
    fig.savefig(buf, dpi=200, bbox_inches='tight')
    buf.seek(0)
    st.download_button("Download plan as PNG", data=buf, file_name="layout_plan.png", mime="image/png")
