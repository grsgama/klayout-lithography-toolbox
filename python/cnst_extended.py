import pya
import math
import re
import unicodedata

class MergedPCell(pya.PCellDeclarationHelper):
    """Base class of the PCells: merges overlapping shapes of the same layer.

    Overlaps would be exposed twice if the data preparation does not merge them. Layers
    without overlaps are left as drawn. Arrays do not use this class, since merging
    their copies would increase the file size.

    It also keeps the fields without effect out of the form. They remain parameters, so
    that saved layouts keep opening, with the values that they had.
    """
    never_used = ()  # parameters that this PCell ignores: hidden
    # {parameter: {selector: values of the selector for which the parameter has no effect}}
    hidden_for = {}
    # {parameter with choices: the choice that draws the same as a text out of the list}.
    # KLayout would replace such a text, in an old layout, by the first choice.
    other_choice = {}

    def param(self, name, value_type, description, hidden=False, **options):
        return super(MergedPCell, self).param(name, value_type, description, hidden=hidden or name in self.never_used, **options)

    def _listed(self, name, value):
        choices = next(p.choice_values() for p in self.get_parameters() if p.name == name)
        return value if value in choices else self.other_choice[name]

    def coerce_parameters(self, layout, parameters):
        names = [p.name for p in self.get_parameters()]
        parameters = [self._listed(n, v) if n in self.other_choice else v for n, v in zip(names, parameters)]
        return super(MergedPCell, self).coerce_parameters(layout, parameters)

    def callback(self, layout, name, states):
        """Called by the form of KLayout 0.28 or later, when it opens and after each change."""
        for name in self.other_choice:
            state = states.parameter(name)
            state.value = self._listed(name, state.value)
        for name, rules in self.hidden_for.items():
            states.parameter(name).visible = not any(states.parameter(s).value in values for s, values in rules.items())

    def produce(self, layout, layers, parameters, cell):
        super(MergedPCell, self).produce(layout, layers, parameters, cell)
        for li in layout.layer_indexes():
            shapes = cell.shapes(li)
            if shapes.is_empty():
                continue
            region = pya.Region(shapes)
            region.merged_semantics = False
            merged = region.merged()
            if sum(p.area() for p in region.each()) > merged.area():
                # Texts are not part of the region and must be kept
                for shape in list(shapes.each(pya.Shapes.SRegions)):
                    shapes.erase(shape)
                shapes.insert(merged)

def hidden_by(selector, without_effect):
    """MergedPCell.hidden_for, from {value of the selector: "names of the parameters without effect"}."""
    rules = {}
    for value, names in without_effect.items():
        for name in names.split():
            rules.setdefault(name, {selector: []})[selector].append(value)
    return rules

def snap(x):
    """Rounds a coordinate, already divided by dbu, to the database grid.

    Half values always go up, so that widths do not depend on the position, unlike
    int() (truncates) and round() (half to even). The tolerance absorbs float noise.
    """
    return math.floor(x + 0.5 + 1e-6)

def count(x):
    """Whole number of times that fit in the ratio x.

    The tolerance avoids losing one when the exact ratio is an integer but float
    noise leaves it just below, e.g. 0.3 / 0.1 = 2.9999999999999996.
    """
    return int(x + 1e-6)



# =====================================================================
# EXTENDED NIST NANOLITHOGRAPHY & MEMS/NEMS PCells
# =====================================================================

# 1. Torus Wave Boundary
def draw_torus_wave(layout, rad_in, rad_out, n, amp, num_sides, phase_out_of_phase):
    dbu = layout.dbu
    pts = []
    c = 2.0 * math.pi / num_sides
    # inner boundary
    for i in range(num_sides + 1):
        angle = i * c
        r_in = rad_in + amp * math.sin(angle * n)
        pts.append(pya.Point(snap(r_in * math.cos(angle) / dbu), snap(r_in * math.sin(angle) / dbu)))
    # outer boundary
    for j in range(num_sides, -1, -1):
        angle = j * c
        if phase_out_of_phase:
            r_out = rad_out + amp * math.cos(angle * n)
        else:
            r_out = rad_out + amp * math.sin(angle * n)
        pts.append(pya.Point(snap(r_out * math.cos(angle) / dbu), snap(r_out * math.sin(angle) / dbu)))
    
    return pya.Polygon(pts)

# 2. Fractals Recursive Draw Helpers
def draw_sierpinski_carpet(dbu, x, y, size, iterations, region):
    if iterations == 0:
        region.insert(pya.Box(snap((x - size/2)/dbu), snap((y - size/2)/dbu), snap((x + size/2)/dbu), snap((y + size/2)/dbu)))
    else:
        new_size = size / 3.0
        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:
                if dx == 0 and dy == 0:
                    continue
                draw_sierpinski_carpet(dbu, x + dx * size/3.0, y + dy * size/3.0, new_size, iterations - 1, region)

def draw_sierpinski_triangle(dbu, x, y, L, iterations, region):
    if iterations == 0:
        pts = [
            pya.Point(snap(x/dbu), snap(y/dbu)),
            pya.Point(snap((x + L/2)/dbu), snap((y + L)/dbu)),
            pya.Point(snap((x + L)/dbu), snap(y/dbu))
        ]
        region.insert(pya.Polygon(pts))
    else:
        draw_sierpinski_triangle(dbu, x, y, L/2, iterations - 1, region)
        draw_sierpinski_triangle(dbu, x + L/4, y + L/2, L/2, iterations - 1, region)
        draw_sierpinski_triangle(dbu, x + L/2, y, L/2, iterations - 1, region)

def draw_vicsek_saltire(dbu, x, y, L, iterations, region):
    if iterations == 0:
        hl = L / 2.0
        offsets = [(0.0, 0.0), (-L, -L), (L, -L), (L, L), (-L, L)]
        for dx, dy in offsets:
            cx, cy = x + dx, y + dy
            region.insert(pya.Box(snap((cx - hl)/dbu), snap((cy - hl)/dbu), snap((cx + hl)/dbu), snap((cy + hl)/dbu)))
    else:
        offsets = [(0.0, 0.0), (-L, -L), (L, -L), (L, L), (-L, L)]
        for dx, dy in offsets:
            draw_vicsek_saltire(dbu, x + dx, y + dy, L/3.0, iterations - 1, region)

def draw_vicsek_cross(dbu, x, y, L, iterations, region):
    if iterations == 0:
        hl = L / 2.0
        offsets = [(0.0, 0.0), (-L, 0.0), (0.0, -L), (L, 0.0), (0.0, L)]
        for dx, dy in offsets:
            cx, cy = x + dx, y + dy
            region.insert(pya.Box(snap((cx - hl)/dbu), snap((cy - hl)/dbu), snap((cx + hl)/dbu), snap((cy + hl)/dbu)))
    else:
        offsets = [(0.0, 0.0), (-L, 0.0), (0.0, -L), (L, 0.0), (0.0, L)]
        for dx, dy in offsets:
            draw_vicsek_cross(dbu, x + dx, y + dy, L/3.0, iterations - 1, region)

# 3. Interdigitated Electrodes Draw Helper
def draw_interdigitated_electrodes(layout, type_val, w1, w2, length1, length2, overlap, num_elec, pitch, base_h, base_w):
    dbu = layout.dbu
    region = pya.Region()
    
    if type_val in [1, 2]:
        offset_y = 0.0
        if type_val == 2:
            offset_y = -base_h + w2
        # Base pad
        region.insert(pya.Box(0, snap(offset_y/dbu), snap(base_w/dbu), snap((offset_y + base_h)/dbu)))
        # Spine
        spine_r = pya.Box(snap(base_w/dbu), 0, snap((base_w + length2 + (num_elec - 1)*pitch + w1)/dbu), snap(w2/dbu))
        region.insert(spine_r)
        
        # Fingers
        start_x = base_w + length2
        for i in range(num_elec):
            fx = start_x + i * pitch
            region.insert(pya.Box(snap(fx/dbu), snap(w2/dbu), snap((fx + w1)/dbu), snap((w2 + length1)/dbu)))
            
        # Rotate 180 and union
        if overlap <= length1:
            temp = region.dup()
            offset_x = (num_elec - 1) * pitch + 2.0 * start_x + w1 - pitch / 2.0
            offset_y_shift = 2.0 * length1 + 2.0 * w2 - overlap
            
            trans = pya.Trans(pya.Trans.R180, snap(offset_x/dbu), snap(offset_y_shift/dbu))
            temp.transform(trans)
            region.insert(temp)
            
        if type_val == 2:
            region.transform(pya.Trans(0, snap(-offset_y/dbu)))
            
    elif type_val in [3, 4]:
        offset_y_base = 0.0
        if type_val == 4:
            offset_y_base = -base_h + w2
            
        bond_pad = pya.Region(pya.Box(0, snap(offset_y_base/dbu), snap(base_w/dbu), snap((offset_y_base + base_h)/dbu)))
        region.insert(bond_pad.dup())
        
        # Bottom spine
        region.insert(pya.Box(snap(base_w/dbu), 0, snap((base_w + length2 + (num_elec - 1)*pitch + w1)/dbu), snap(w2/dbu)))
        
        # Second bond pad shifted in Y
        offset_y = 2.0 * length1 + 2.0 * w2 - base_h - overlap
        temp_pad = bond_pad.dup()
        if type_val == 4:
            temp_pad.transform(pya.Trans(0, snap((offset_y - 2.0 * offset_y_base)/dbu)))
        else:
            temp_pad.transform(pya.Trans(0, snap(offset_y/dbu)))
        region.insert(temp_pad)
        
        # Top spine
        region.insert(pya.Box(snap(base_w/dbu), snap((offset_y + base_h - w2)/dbu), snap((base_w + length2 + (num_elec - 1)*pitch + w1 + pitch/2.0)/dbu), snap((offset_y + base_h)/dbu)))
        
        # Fingers
        start_x = base_w + length2
        for i in range(num_elec + 1):
            if i < num_elec:
                region.insert(pya.Box(snap((i*pitch + start_x)/dbu), snap(w2/dbu), snap((i*pitch + start_x + w1)/dbu), snap((w2 + length1)/dbu)))
            
            fy_start = w2 + length1 - overlap
            fy_end = offset_y + base_h - w2
            region.insert(pya.Box(snap((i*pitch + start_x - pitch/2.0)/dbu), snap(fy_start/dbu), snap((i*pitch + start_x + w1 - pitch/2.0)/dbu), snap(fy_end/dbu)))
            
        if type_val == 4:
            region.transform(pya.Trans(0, snap(-offset_y_base/dbu)))
            
    elif type_val == 5:
        region.insert(pya.Box(0, 0, snap(base_w/dbu), snap(base_h/dbu)))
        region.insert(pya.Box(snap(base_w/dbu), snap((base_h/2.0 - w2/2.0)/dbu), snap((base_w + length2 + w2)/dbu), snap((base_h/2.0 + w2/2.0)/dbu)))
        
        center_offset_y = (2.0 * length1 + 2.0 * w2 - overlap) / 2.0
        start_x = base_w + length2 + w2
        start_y = base_h / 2.0 + w2 / 2.0
        
        region.insert(pya.Box(snap(start_x/dbu), snap((base_h/2.0 - center_offset_y)/dbu), snap((start_x + w2)/dbu), snap(start_y/dbu)))
        region.insert(pya.Box(snap((start_x + w2)/dbu), snap((base_h/2.0 - center_offset_y)/dbu), snap((start_x + w2 + (num_elec - 1)*pitch + pitch)/dbu), snap((base_h/2.0 - center_offset_y + w2)/dbu)))
        
        start_x_f = start_x + w2 + pitch - w1
        for i in range(num_elec):
            fx = start_x_f + i * pitch
            region.insert(pya.Box(snap(fx/dbu), snap((base_h/2.0 - center_offset_y)/dbu), snap((fx + w1)/dbu), snap((base_h/2.0 - center_offset_y + length1 + w2)/dbu)))
            
        if overlap <= length1:
            temp = region.dup()
            offset_x = (num_elec - 1) * pitch + 2.0 * start_x_f + w1 - pitch / 2.0
            trans = pya.Trans(pya.Trans.R180, snap(offset_x/dbu), snap(base_h/dbu))
            temp.transform(trans)
            region.insert(temp)
            
    return region

# 4. Custom Barcode Draw Helper
# Nine elements per character, bar and space in turns: 1 = wide, 0 = narrow. Always three wide ones
CODE_39 = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. *$/+%", (
    "000110100 100100001 001100001 101100000 000110001 100110000 001110000 000100101 100100100 001100100 "
    "100001001 001001001 101001000 000011001 100011000 001011000 000001101 100001100 001001100 000011100 "
    "100000011 001000011 101000010 000010011 100010010 001010010 000000111 100000110 001000110 000010110 "
    "110000001 011000001 111000000 010010001 110010000 011010000 010000101 110000100 011000100 010010100 "
    "010101000 010100010 010001010 000101010").split()))

def draw_barcode_39(layout, text, x_start, y_start, height, bar_width):
    """Code 39 bars of the text, with the start and stop characters. Raises ValueError for
    a text that the code cannot write, instead of drawing bars that read as another text."""
    dbu = layout.dbu
    region = pya.Region()
    text = text.upper()
    if text != text.strip():  # the code would keep a space that nobody sees in the form
        raise ValueError("the text starts or ends with a space")
    wrong = sorted({char for char in text if char == "*" or char not in CODE_39})
    if not text or wrong:
        raise ValueError(f"a Code 39 barcode cannot write {' '.join(wrong)}" if text else "the text is empty")

    curr_x = x_start
    for char in "*" + text + "*":
        for idx, bit in enumerate(CODE_39[char]):
            # Wide elements as in the NIST reticles: 450 um for narrow ones of 200 um
            w = bar_width * 2.25 if bit == "1" else bar_width
            if idx % 2 == 0:
                region.insert(pya.Box(snap(curr_x/dbu), snap(y_start/dbu), snap((curr_x + w)/dbu), snap((y_start + height)/dbu)))
            curr_x += w
        # Space between characters
        curr_x += bar_width
    return region

# 5. Bezier Curve Utilities
def compute_bezier_pts(x1, y1, cx1, cy1, cx2, cy2, x2, y2, n_pts):
    pts = []
    for i in range(n_pts + 1):
        t = i / float(n_pts)
        u = 1.0 - t
        # P(t) = u^3 * P0 + 3 * u^2 * t * P1 + 3 * u * t^2 * P2 + t^3 * P3
        bx = u**3 * x1 + 3.0 * u**2 * t * cx1 + 3.0 * u * t**2 * cx2 + t**3 * x2
        by = u**3 * y1 + 3.0 * u**2 * t * cy1 + 3.0 * u * t**2 * cy2 + t**3 * y2
        pts.append((bx, by))
    return pts

# 6. Smooth transitions (Fillets)
def create_fillet_points(x_center, y_center, r_x, r_y, start_deg, end_deg, n_pts):
    pts = []
    start_rad = math.radians(start_deg)
    end_rad = math.radians(end_deg)
    step = (end_rad - start_rad) / n_pts
    for i in range(n_pts + 1):
        ang = start_rad + i * step
        pts.append((x_center + r_x * math.cos(ang), y_center + r_y * math.sin(ang)))
    return pts

# 7. Anchors helper
def create_dc_anchors(dbu, width, base_h, base_ext, anchor_dist, anchor_layer):
    # Left anchor
    ax1 = anchor_dist
    ay1 = anchor_dist
    ax2 = base_ext - anchor_dist
    ay2 = base_h - anchor_dist
    r_anc = pya.Region()
    if ax1 < ax2 and ay1 < ay2:
        r_anc.insert(pya.Box(snap(ax1/dbu), snap(ay1/dbu), snap(ax2/dbu), snap(ay2/dbu)))
        
    # Right anchor (mirrored)
    bx1 = base_ext + width + anchor_dist
    bx2 = 2.0 * base_ext + width - anchor_dist
    if bx1 < bx2:
        r_anc.insert(pya.Box(snap(bx1/dbu), snap(ay1/dbu), snap(bx2/dbu), snap(ay2/dbu)))
        
    return r_anc

# 8. Grating Coupler Hyperbolic Teeth Helper
def grating_coupling_angle(lambda0, n_eff, n_clad, grating_period):
    """Coupling angle in radians. Raises RuntimeError if the parameters allow none.

    Phase matching along the axis: n_eff - n_clad * cos(theta) = lambda0 / grating_period.
    draw_grating_teeth uses the same relation, so the teeth get the requested period.
    """
    if lambda0 <= 0 or grating_period <= 0 or n_clad <= 0:
        raise RuntimeError("Design Wavelength, Cladding Index and Grating Period must be greater than 0")
    cos_theta = (n_eff - lambda0 / grating_period) / n_clad
    if abs(cos_theta) > 1.0 + 1e-9:
        # Rounded inwards, so that the suggested limits are valid
        limits = []
        if n_eff > -n_clad:
            limits.append(f"at least {math.ceil(lambda0 / (n_eff + n_clad) * 1e4) / 1e4:g} um")
        if n_eff > n_clad:
            limits.append(f"at most {math.floor(lambda0 / (n_eff - n_clad) * 1e4) / 1e4:g} um")
        hint = f" For this wavelength and these indices, use a period of {' and '.join(limits)}." if limits else ""
        raise RuntimeError(
            f"Incompatible Design Wavelength ({lambda0:g} um), Effective Index ({n_eff:g}), Cladding Index "
            f"({n_clad:g}) and Grating Period ({grating_period:g} um): (n_eff - wavelength/period) / n_clad = "
            f"{cos_theta:.4g}, but it must be from -1 to 1.{hint}")
    return math.acos(max(-1.0, min(1.0, cos_theta)))

def draw_grating_teeth(layout, Q1, lambda0, nEff, nCladding, theta, thetaC, gratingPeriod, ratio, numElements, numSides, endcaps):
    dbu = layout.dbu
    region = pya.Region()
    angle_start = -abs(thetaC) / 2.0
    c = abs(thetaC) * (math.pi / 180.0) / numSides
    
    for k in range(Q1 - numElements, Q1):
        pts_forward = []
        pts_backward = []
        for i in range(numSides + 1):
            phi = math.radians(angle_start) + i * c
            r = (k * lambda0) / (nEff - nCladding * math.cos(phi) * math.cos(theta))
            if endcaps:
                r -= gratingPeriod * ratio / 2.0
            x = r * math.cos(phi)
            y = r * math.sin(phi)
            pts_forward.append(pya.Point(snap(x/dbu), snap(y/dbu)))
            
        if endcaps:
            # Strokepath with width = gratingPeriod * ratio
            w_dbu = snap((gratingPeriod * ratio)/dbu)
            path = pya.Path(pts_forward, w_dbu)
            region.insert(path.simple_polygon())
        else:
            # Draw closed polygon by sweeping back on inner boundary
            for j in range(numSides, -1, -1):
                phi = math.radians(angle_start) + j * c
                r = (k * lambda0) / (nEff - nCladding * math.cos(phi) * math.cos(theta)) - gratingPeriod * ratio
                x = r * math.cos(phi)
                y = r * math.sin(phi)
                pts_backward.append(pya.Point(snap(x/dbu), snap(y/dbu)))
            poly_pts = pts_forward + pts_backward
            region.insert(pya.Polygon(poly_pts))
            
    return region

# 9. Ellipse Helper
def draw_ellipse(dbu, x, y, rx, ry, num_sides):
    pts = []
    da = 2.0 * math.pi / num_sides
    for i in range(num_sides):
        angle = i * da
        pts.append(pya.Point(snap((x + rx * math.cos(angle))/dbu), snap((y + ry * math.sin(angle))/dbu)))
    return pya.Polygon(pts)

# 10. Torus Arc Helper (draws a hollow circular sector/arc)
def draw_torus_arc(dbu, x, y, r, w, angle_start, angle_stop, num_sides):
    rin = r - w / 2.0
    r_out = r + w / 2.0
    rad_start = math.radians(angle_start)
    rad_stop = math.radians(angle_stop)
    angle_diff = angle_stop - angle_start
    if angle_diff < 0:
        angle_diff += 360.0
    
    pts = []
    da = math.radians(angle_diff) / num_sides
    # inner boundary sweep
    for i in range(num_sides + 1):
        a = rad_start + i * da
        pts.append(pya.Point(snap((x + rin * math.cos(a))/dbu), snap((y + rin * math.sin(a))/dbu)))
    # outer boundary sweep reversed
    for i in range(num_sides, -1, -1):
        a = rad_start + i * da
        pts.append(pya.Point(snap((x + r_out * math.cos(a))/dbu), snap((y + r_out * math.sin(a))/dbu)))
    return pya.Polygon(pts)

# 11. S-bend Funnel Helper (symmetric taper/transition via Bezier curves)
def draw_sbend_funnel(dbu, L, H, w1, n_points):
    # control points are (L/2, w1/2) and (L/2, H - w1/2), start at (0, w1/2), end at (L, H)
    pts = []
    for step in range(n_points + 1):
        t = step / float(n_points)
        omt = 1.0 - t
        x = 3.0 * omt * omt * t * (L/2.0) + 3.0 * omt * t * t * (L/2.0) + t * t * t * L
        y = omt * omt * omt * (w1/2.0) + 3.0 * omt * omt * t * (w1/2.0) + 3.0 * omt * t * t * (H - w1/2.0) + t * t * t * H
        pts.append((x, y))
    
    poly_pts = []
    for x, y in pts:
        poly_pts.append(pya.Point(snap(x/dbu), snap(y/dbu)))
    # mirror upper curve along the central axis (y=0) to form the closed funnel shape
    for x, y in reversed(pts):
        poly_pts.append(pya.Point(snap(x/dbu), snap(-y/dbu)))
    return pya.Polygon(poly_pts)

# 12. Double Spiral Delay Line (Archimedean)
def draw_spiral_delay_line(dbu, w1, n_turns, separation, length, num_sides):
    a_param = (separation + w1) / (2.0 * math.pi)
    upper_lim = 2.0 * n_turns * math.pi
    inc = 2.0 * math.pi / num_sides
    steps = count(upper_lim / inc)
    
    # Spiral 1 (theta: 0 to upper_lim)
    spiral1 = []
    for step in range(steps + 1):
        theta = step * inc
        r = a_param * theta
        x = r * math.cos(theta)
        y = r * math.sin(theta)
        spiral1.append(pya.DPoint(x, y))
    # append straight extension y + length
    last = spiral1[-1]
    spiral1.append(pya.DPoint(last.x, last.y + length))
    
    # Spiral 2 (theta: 0 to upper_lim, r = -a * theta)
    spiral2 = []
    for step in range(steps + 1):
        theta = step * inc
        r = -a_param * theta
        x = r * math.cos(theta)
        y = r * math.sin(theta)
        spiral2.append(pya.DPoint(x, y))
    # append straight extension y - length
    last = spiral2[-1]
    spiral2.append(pya.DPoint(last.x, last.y - length))
    
    spiral2.reverse()
    combined = spiral2 + spiral1
    
    pts = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in combined]
    path = pya.Path(pts, snap(w1/dbu))
    return pya.Region(path.simple_polygon())

# 13. Stress-Relief Beam with Curved Ends (Anchor Fillets)
def draw_beam_curved_ends(dbu, L, W, r, num_sides, centered):
    beam = pya.Region(pya.Box(0, snap(-W/(2.0*dbu)), snap(L/dbu), snap(W/(2.0*dbu))))
    
    # endBox at (0,0) going in +Y: rect from -r - W/2 to r + W/2, y from 0 to r
    end_box = pya.Region(pya.Box(snap((-r - W/2.0)/dbu), 0, snap((r + W/2.0)/dbu), snap(r/dbu)))
    circ1 = pya.Region(draw_ellipse(dbu, r + W/2.0, r, r, r, num_sides))
    circ2 = pya.Region(draw_ellipse(dbu, -r - W/2.0, r, r, r, num_sides))
    end_box -= circ1
    end_box -= circ2
    
    # left end: end_box rotated -90 deg
    left_end = end_box.dup()
    left_end.transform(pya.Trans(pya.Trans.R270, 0, 0))
    
    # right end: end_box rotated 90 deg and translated to L
    right_end = end_box.dup()
    right_end.transform(pya.Trans(pya.Trans.R90, snap(L/dbu), 0))
    
    beam.insert(left_end)
    beam.insert(right_end)
    
    if centered:
        beam.transform(pya.Trans(snap(-L/(2.0*dbu)), 0))
        
    return beam

# Array target helpers
def parse_pcell_params(decl, text):
    """Converts "name=value; name=value" to a parameter dictionary for a PCell.

    Raises RuntimeError if a name does not exist or a value does not fit its type.
    """
    decls = {p.name: p for p in decl.get_parameters()}
    params = {}
    for item in text.split(";"):
        if not item.strip():
            continue
        name, sep, value = (part.strip() for part in item.partition("="))
        if not sep:
            raise RuntimeError(f"Invalid parameter '{item.strip()}': use name=value; name=value")
        if name not in decls:
            raise RuntimeError(f"Unknown parameter '{name}'. Available: {', '.join(decls)}")
        if name in params:
            raise RuntimeError(f"Parameter '{name}' given more than once")

        p = decls[name]
        invalid = f"Invalid value '{value}' for parameter '{name}': "
        if p.type == p.TypeDouble:
            try:
                parsed = float(value)
            except ValueError:
                parsed = math.nan
            if not math.isfinite(parsed):
                raise RuntimeError(invalid + "expected a number, e.g. 2.5")
        elif p.type == p.TypeInt:
            try:
                parsed = int(value)
            except ValueError:
                raise RuntimeError(invalid + "expected an integer") from None
        elif p.type == p.TypeBoolean:
            if value.lower() not in ("true", "false", "1", "0"):
                raise RuntimeError(invalid + "expected true or false")
            parsed = value.lower() in ("true", "1")
        elif p.type == p.TypeLayer:
            match = re.fullmatch(r"(\d+)(?:/(\d+))?", value)
            if match is None:
                raise RuntimeError(invalid + "expected a layer, e.g. 5/0")
            parsed = pya.LayerInfo(int(match.group(1)), int(match.group(2) or 0))
        elif p.type == p.TypeString:
            parsed = value
        else:
            raise RuntimeError(f"Parameter '{name}' cannot be set as text")

        choices = p.choice_values()
        # In these, a text out of the list is accepted, as before they had a list
        if choices and parsed not in choices and name not in getattr(decl, "other_choice", ()):
            raise RuntimeError(invalid + f"expected one of {', '.join(map(str, choices))}")
        params[name] = parsed
    return params

def find_array_target(layout, lib_name, cell_name, layer_info, cell_params):
    """Returns the cell to repeat in an array, or None if no cell was chosen.

    A library PCell cannot see the user's layout, so the target must be a PCell or
    a static cell of a library. The array layer is used unless cell_params sets
    another one. Raises RuntimeError if the target or a parameter is not valid.
    """
    # "target_cell" was the default when the name could not be resolved at all
    if cell_name in ("", "target_cell"):
        if cell_params.strip():
            raise RuntimeError("Cell parameters were given, but no cell to array")
        return None
    lib = pya.Library.library_by_name(lib_name)
    if lib is None:
        raise RuntimeError(f"Library '{lib_name}' not found")

    # A library must not create a proxy to itself
    own = lib.layout() is layout
    decl = lib.layout().pcell_declaration(cell_name)
    if decl is not None:
        params = {}
        if any(p.name == "layer" and p.type == p.TypeLayer for p in decl.get_parameters()):
            params["layer"] = layer_info
        given = parse_pcell_params(decl, cell_params)
        # An array saved with this target must keep its drawing, so the option still has to be given here
        if cell_name == "Hexagonal_Array" and "regular" not in given:
            params["regular"] = False
        params.update(given)
        target = layout.create_cell(cell_name, params) if own else layout.create_cell(cell_name, lib_name, params)
    else:
        target = layout.cell(cell_name) if own else layout.create_cell(cell_name, lib_name)
    if target is None:
        raise RuntimeError(f"Cell '{cell_name}' not found in library '{lib_name}'")
    if decl is None and cell_params.strip():
        raise RuntimeError(f"'{cell_name}' is not a PCell and has no parameters")
    return target

# 14. Draw Text PCell helper
# What has no plain letter of its own in Unicode
PLAIN = {"\u00b5": "u", "\u03bc": "u", "\u00f8": "o", "\u00d8": "O", "\u00e6": "ae", "\u00c6": "AE", "\u0153": "oe", "\u0152": "OE",
         "\u00df": "ss", "\u00d7": "x", "\u2044": "/", "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2018": "'", "\u2019": "'", "`": "'",
         "\u201c": '"', "\u201d": '"', "\u00b0": "deg", "\u03a9": "ohm"}

def plain_text(text):
    """The text with only what the font of KLayout has, which leaves out any other character without a warning.

    Accented letters lose the accent, and what has no equivalent becomes a question mark.
    """
    result = []
    for char in unicodedata.normalize("NFC", text):
        if char not in PLAIN and char.isascii():
            result.append(char)
            continue
        parts = [PLAIN.get(c, c) for c in unicodedata.normalize("NFKD", PLAIN.get(char, char)) if not unicodedata.combining(c)]
        result.append("".join(c if c.isascii() else "?" for c in parts))
    return "".join(result)

def text_region(layout, layer_info, text_str, size):
    # create_cell returns None if the library or the PCell does not exist
    text_cell = layout.create_cell("TEXT", "Basic", {"text": plain_text(text_str), "layer": layer_info, "mag": size})
    if text_cell is None:
        raise RuntimeError("PCell 'TEXT' not found in library 'Basic'")
    return pya.Region(text_cell.begin_shapes_rec(layout.layer(layer_info))).merged()

def draw_text(layout, cell, layer_info, text_str, x, y, size, max_width=None, cut_from=None, centered=False):
    """Places a text label. x, y is its lower left corner or, if centered, its center.

    With max_width (um), a label that is wider is reduced to fit. With cut_from, the label
    is cut out of that region, to be visible on a filled area, instead of being drawn.
    A failure is reported on the layout's error layer and in the log, so that the rest of
    the PCell geometry is still produced.
    """
    dbu = layout.dbu
    try:
        glyphs = text_region(layout, layer_info, text_str, size)
        if glyphs.is_empty():
            return
        width = glyphs.bbox().right * dbu
        if max_width is not None and width > max_width:
            glyphs = text_region(layout, layer_info, text_str, size * max_width / width)
        if centered:
            glyphs.move(-glyphs.bbox().center().x, -glyphs.bbox().center().y)
        # Copied as shapes, and not as an instance, so that MergedPCell can merge it
        glyphs.move(snap(x/dbu), snap(y/dbu))
        if cut_from is not None:
            cut_from -= glyphs
        else:
            cell.shapes(layout.layer(layer_info)).insert(glyphs)
    except Exception as e:
        msg = f"Could not create text label '{text_str}': {e}"
        pya.Logger.error(msg)
        cell.shapes(layout.error_layer()).insert(pya.Text(msg, pya.Trans(snap(x/dbu), snap(y/dbu))))

# 15. Siemens Star
def draw_siemens_star(layout, rad, width, is_pi, n_pi, num_sides):
    dbu = layout.dbu
    region = pya.Region()
    w = (n_pi * math.pi) if is_pi else width
    num_elements = count((math.pi * 2.0 * rad) / (2.0 * w))
    if num_elements < 2:
        num_elements = 2
    d_theta = math.pi * 2.0 / num_elements
    for i in range(num_elements):
        theta = i * d_theta
        pts = [
            pya.Point(0, 0),
            pya.Point(snap((rad * math.cos(theta) - (-w/2.0) * math.sin(theta))/dbu),
                      snap((rad * math.sin(theta) + (-w/2.0) * math.cos(theta))/dbu)),
            pya.Point(snap((rad * math.cos(theta) - (w/2.0) * math.sin(theta))/dbu),
                      snap((rad * math.sin(theta) + (w/2.0) * math.cos(theta))/dbu))
        ]
        region.insert(pya.Polygon(pts))
    return region

# 16. LSA Pattern
def draw_lsa_pattern(layout, height, num_lines, start_w, end_w, delta_w, space):
    dbu = layout.dbu
    region = pya.Region()
    curr_x = 0.0
    w = start_w
    while w <= end_w + 1e-9:
        h = height
        for i in range(num_lines):
            if w < h:
                v_box = pya.Box(0, 0, snap(w/dbu), snap(h/dbu))
                h_box = pya.Box(0, 0, snap(h/dbu), snap(w/dbu))
                l_shape = pya.Region(v_box).join(pya.Region(h_box))
                l_shape.transform(pya.Trans(snap((curr_x + 2 * i * w)/dbu), snap((2 * i * w)/dbu)))
                region.insert(l_shape)
                h -= 2.0 * w
            else:
                break
        curr_x += height + space
        w += delta_w
    return region

# 17. General Spiral Delay Line
def draw_spiral_delay_line_generic(layout, style, turns, width, separation, a_coeff, resolution, length, is_inverse, sleeveWidth, skipped_turns):
    dbu = layout.dbu
    pts = []
    
    if skipped_turns > 0:
        pitch = separation + width if style == "Archimedean" else 2.0 * math.pi * width
        pitch_fact = pitch / (2.0 * math.pi)
        start_theta = skipped_turns * 2.0 * math.pi
        end_theta = (skipped_turns + turns) * 2.0 * math.pi
        inc = 2.0 * math.pi / resolution
        
        # Spiral 1 (theta: start_theta to end_theta)
        spiral1 = []
        theta = start_theta
        while theta <= end_theta + 1e-9:
            if style == "Archimedean":
                r = pitch_fact * theta
            else:
                r = a_coeff * math.sqrt(theta)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            spiral1.append(pya.DPoint(x, y))
            theta += inc
        last = spiral1[-1]
        spiral1.append(pya.DPoint(last.x, last.y + length))
        
        # Spiral 2
        spiral2 = []
        theta = start_theta
        while theta <= end_theta + 1e-9:
            if style == "Archimedean":
                r = -pitch_fact * theta
            else:
                r = -a_coeff * math.sqrt(theta)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            spiral2.append(pya.DPoint(x, y))
            theta += inc
        last = spiral2[-1]
        spiral2.append(pya.DPoint(last.x, last.y - length))
        
        spiral2.reverse()
        combined = spiral2 + [pya.DPoint(0,0)] + spiral1
        pts = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in combined]
    else:
        inc = 2.0 * math.pi / resolution
        upper_lim = 2.0 * turns * math.pi
        
        spiral1 = []
        theta = 0.0
        while theta <= upper_lim + 1e-9:
            if style == "Archimedean":
                r = ((separation + width) / (2.0 * math.pi)) * theta
            else:
                r = a_coeff * math.sqrt(theta)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            spiral1.append(pya.DPoint(x, y))
            theta += inc
        last = spiral1[-1]
        spiral1.append(pya.DPoint(last.x, last.y + length))
        
        spiral2 = []
        theta = 0.0
        while theta <= upper_lim + 1e-9:
            if style == "Archimedean":
                r = -((separation + width) / (2.0 * math.pi)) * theta
            else:
                r = -a_coeff * math.sqrt(theta)
            x = r * math.cos(theta)
            y = r * math.sin(theta)
            spiral2.append(pya.DPoint(x, y))
            theta += inc
        last = spiral2[-1]
        spiral2.append(pya.DPoint(last.x, last.y - length))
        
        spiral2.reverse()
        combined = spiral2 + spiral1
        pts = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in combined]
        
    if is_inverse:
        s_w = width + 2.0 * sleeveWidth
        path_sleeve = pya.Path(pts, snap(s_w/dbu)).simple_polygon()
        path_core = pya.Path(pts, snap(width/dbu)).simple_polygon()
        return pya.Region(path_sleeve) - pya.Region(path_core)
    else:
        path = pya.Path(pts, snap(width/dbu))
        return pya.Region(path.simple_polygon())

# 18. Bent Beams
def draw_bent_beam(layout, width, length1, length2, length3, baseHeight, baseWidth, anchorDistance):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchors = pya.Region()
    
    r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
    r_struct.insert(pya.Box(snap((baseWidth + length1)/dbu), 0, snap((2.0 * baseWidth + length1)/dbu), snap(baseHeight/dbu)))
    
    pts = [
        pya.Point(snap((baseWidth - width/2.0)/dbu), snap(baseHeight/2.0/dbu)),
        pya.Point(snap((baseWidth + length2)/dbu), snap((baseHeight/2.0 + length3)/dbu)),
        pya.Point(snap((baseWidth + length1 + width/2.0)/dbu), snap(baseHeight/2.0/dbu))
    ]
    path = pya.Path(pts, snap(width/dbu))
    r_struct.insert(path.simple_polygon())
    
    if anchorDistance < baseWidth / 2.0 and anchorDistance < baseHeight / 2.0:
        anc_box = pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseWidth - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu))
        r_anchors.insert(anc_box)
        r_anchors.insert(anc_box.transformed(pya.Trans(snap((baseWidth + length1)/dbu), 0)))
        
    return r_struct, r_anchors

def draw_bent_beam_array(layout, width, length1, length2, length3, length4, hOffset, pitch, numElements, centralBeamWidth, dimpleHeight, dimpleWidth, baseWidth, anchorDistance):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchors = pya.Region()
    r_dimples = pya.Region()
    
    baseHeight = 2.0 * hOffset + pitch * (numElements - 1)
    r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
    r_struct.insert(pya.Box(snap((baseWidth + length1)/dbu), 0, snap((2.0 * baseWidth + length1)/dbu), snap(baseHeight/dbu)))
    
    for i in range(numElements):
        pts = [
            pya.Point(snap((baseWidth - width/2.0)/dbu), snap((hOffset + i * pitch)/dbu)),
            pya.Point(snap((baseWidth + length2)/dbu), snap((hOffset + length3 + i * pitch)/dbu)),
            pya.Point(snap((baseWidth + length1 + width/2.0)/dbu), snap((hOffset + i * pitch)/dbu))
        ]
        path = pya.Path(pts, snap(width/dbu))
        r_struct.insert(path.simple_polygon())
        
    centralBeamHeight = 2.0 * length4 + pitch * (numElements - 1)
    central = pya.Region(pya.Box(0, 0, snap(centralBeamWidth/dbu), snap(centralBeamHeight/dbu)))
    central.transform(pya.Trans(snap((baseWidth + length2 - centralBeamWidth/2.0)/dbu), snap((hOffset + length3 - length4)/dbu)))
    r_struct.insert(central)
    
    for i in range(1, numElements - 1):
        cy = pitch * i + hOffset + length3
        r_dimples.insert(pya.Box(snap((baseWidth + length2 - dimpleWidth/2.0)/dbu), snap((cy - dimpleHeight/2.0)/dbu),
                                 snap((baseWidth + length2 + dimpleWidth/2.0)/dbu), snap((cy + dimpleHeight/2.0)/dbu)))
        
    if anchorDistance < baseWidth / 2.0 and anchorDistance < baseHeight / 2.0:
        anc_box = pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseWidth - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu))
        r_anchors.insert(anc_box)
        r_anchors.insert(anc_box.transformed(pya.Trans(snap((baseWidth + length1)/dbu), 0)))
        
    return r_struct, r_anchors, r_dimples

# 19. Bi-Morph Actuator
def draw_bimorph_thermal(layout, width1, width2, width3, width4, length1, length2, length3, pitch, dimpleHeight, dimpleWidth, baseHeight, baseWidth, anchorDistance):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchors = pya.Region()
    r_dimples = pya.Region()
    
    r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
    r_struct.insert(pya.Box(snap(baseWidth/dbu), snap((baseHeight - width1)/dbu), snap((baseWidth + length1)/dbu), snap(baseHeight/dbu)))
    r_struct.insert(pya.Box(snap((baseWidth + length1)/dbu), snap((baseHeight - width4)/dbu), snap((baseWidth + length2)/dbu), snap(baseHeight/dbu)))
    r_struct.insert(pya.Box(snap((baseWidth + length2 - length3)/dbu), snap(baseHeight/dbu), snap((baseWidth + length2)/dbu), snap((baseHeight + width3)/dbu)))
    r_struct.insert(pya.Box(0, snap((baseHeight + width3)/dbu), snap(baseWidth/dbu), snap((2.0 * baseHeight + width3)/dbu)))
    r_struct.insert(pya.Box(snap(baseWidth/dbu), snap((baseHeight + width3)/dbu), snap((baseWidth + length2)/dbu), snap((baseHeight + width3 + width2)/dbu)))
    
    distance = length2 - length1
    if pitch > dimpleWidth and width4 > dimpleHeight and distance > dimpleWidth:
        numPeriods = count(distance / pitch)
        unoccupiedSpace = pitch - dimpleWidth
        edgeOffset = (distance - numPeriods * pitch + unoccupiedSpace) / 2.0
        xOffset = baseWidth + length1 + edgeOffset
        yOffset = baseHeight - (width4 - dimpleHeight) / 2.0 - dimpleHeight
        for i in range(numPeriods):
            r_dimples.insert(pya.Box(snap((xOffset + i * pitch)/dbu), snap(yOffset/dbu), snap((xOffset + i * pitch + dimpleWidth)/dbu), snap((yOffset + dimpleHeight)/dbu)))
            
    if anchorDistance < baseWidth / 2.0 and anchorDistance < baseHeight / 2.0:
        anc_box = pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseWidth - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu))
        r_anchors.insert(anc_box)
        r_anchors.insert(anc_box.dup().transform(pya.Trans(0, snap((baseHeight + width3)/dbu))))
        
    return r_struct, r_anchors, r_dimples

# 21. Linear Drive L1
def draw_linear_drive_l1(layout, width1, length1, length2, length3, gap, numElectrodes, pitch, baseHeight, baseWidth, rotorPitch, anchorDistance):
    dbu = layout.dbu
    r_stators = pya.Region()
    r_anchors = pya.Region()
    r_rotor = pya.Region()
    
    lengthTopElectrodes = (numElectrodes - 1) * pitch + baseWidth
    startX = -lengthTopElectrodes / 2.0 - length3
    r_rotor.insert(pya.Box(snap(startX/dbu), snap(-length2/2.0/dbu), snap(-startX/dbu), snap(length2/2.0/dbu)))
    
    startX = -lengthTopElectrodes / 2.0
    startY = length2 / 2.0 + length1 + gap
    
    stator_single = pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + baseWidth)/dbu), snap((startY + baseHeight)/dbu))
    anchor_single = pya.Box(snap((startX + anchorDistance)/dbu), snap((startY + anchorDistance)/dbu), snap((startX + baseWidth - anchorDistance)/dbu), snap((startY + baseHeight - anchorDistance)/dbu))
    
    for i in range(numElectrodes):
        shift = snap((i * pitch)/dbu)
        r_stators.insert(stator_single.dup().transform(pya.Trans(shift, 0)))
        r_anchors.insert(anchor_single.dup().transform(pya.Trans(shift, 0)))
        
        trans_mirr = pya.Trans(shift, snap((-2.0 * startY - baseHeight)/dbu))
        r_stators.insert(stator_single.dup().transform(trans_mirr))
        r_anchors.insert(anchor_single.dup().transform(trans_mirr))
        
    numMidFingers = count(lengthTopElectrodes / rotorPitch)
    for i in range(numMidFingers + 1):
        fx = i * rotorPitch - lengthTopElectrodes / 2.0
        r_rotor.insert(pya.Box(snap(fx/dbu), snap(length2/2.0/dbu), snap((fx + width1)/dbu), snap((length2/2.0 + length1)/dbu)))
        r_rotor.insert(pya.Box(snap(fx/dbu), snap((-length2/2.0 - length1)/dbu), snap((fx + width1)/dbu), snap(-length2/2.0/dbu)))
        
    return r_stators, r_anchors, r_rotor

# 22. Radial Comb Drive
def draw_comb_radial(layout, w1, r1, w2, r2, wc, gap, numElements, numSides, thetaALL, thetaOverlap, anchorDistance, mirror_mode=False):
    dbu = layout.dbu
    thetaPrime = abs((thetaALL - thetaOverlap) / 2.0)
    totalLengthUpper = (2 * numElements - 1) * wc + 2 * (numElements - 1) * gap
    totalLengthLower = 2 * (numElements - 1) * wc + 2 * (numElements - 1) * gap
    
    r_base = pya.Region()
    
    pts = [
        pya.Point(snap((r1 * math.cos(math.radians(thetaALL)))/dbu), snap((r1 * math.sin(math.radians(thetaALL)))/dbu)),
        pya.Point(snap(((r1 + totalLengthUpper) * math.cos(math.radians(thetaALL)))/dbu), snap(((r1 + totalLengthUpper) * math.sin(math.radians(thetaALL)))/dbu))
    ]
    path = pya.Path(pts, snap(w1/dbu))
    r_base.insert(path.simple_polygon())
    
    r_fingers = pya.Region()
    for i in range(numElements):
        rad_finger = i * (2.0 * wc + 2.0 * gap) + r1 + wc / 2.0
        r_fingers.insert(draw_torus_arc(dbu, 0.0, 0.0, rad_finger, wc, thetaALL - thetaPrime - thetaOverlap, thetaALL, numSides))
        if i < numElements - 1:
            rad_rotor_finger = i * (2.0 * wc + 2.0 * gap) + r1 + wc / 2.0 + gap + wc
            r_base.insert(draw_torus_arc(dbu, 0.0, 0.0, rad_rotor_finger, wc, 0.0, thetaPrime + thetaOverlap, numSides))
            
    pts_anc = [
        pya.Point(snap(((r1 + anchorDistance) * math.cos(math.radians(thetaALL)))/dbu), snap(((r1 + anchorDistance) * math.sin(math.radians(thetaALL)))/dbu)),
        pya.Point(snap(((r1 + totalLengthUpper - anchorDistance) * math.cos(math.radians(thetaALL)))/dbu), snap(((r1 + totalLengthUpper - anchorDistance) * math.sin(math.radians(thetaALL)))/dbu))
    ]
    path_anc = pya.Path(pts_anc, snap((w1 - 2.0 * anchorDistance)/dbu))
    r_anchor = pya.Region(path_anc.simple_polygon())
    
    if mirror_mode:
        trans_mirr = pya.Trans(pya.Trans.M0, 0, 0)
        r_base_m = r_base.dup().transform(trans_mirr)
        r_fingers_m = r_fingers.dup().transform(trans_mirr)
        r_anchor_m = r_anchor.dup().transform(trans_mirr)
        r_base.insert(r_base_m)
        r_fingers.insert(r_fingers_m)
        r_anchor.insert(r_anchor_m)
        
    # The spine lies on the mirror axis: added after mirroring to avoid a duplicate
    r_base.insert(pya.Box(snap(r2/dbu), snap(-w2/2.0/dbu), snap((r2 + (r1 - r2) + totalLengthLower - gap)/dbu), snap(w2/2.0/dbu)))
    
    return r_base, r_fingers, r_anchor

# 23. Folded Springs
def draw_folded_spring(layout, style, width, length1, length2, pitch, amplitude, num_periods, baseHeight, baseWidth, anchorDistance, num_sides, diameter):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchors = pya.Region()
    
    def add_anc(bx, by, w, h):
        if anchorDistance < w/2.0 and anchorDistance < h/2.0:
            r_anchors.insert(pya.Box(snap((bx + anchorDistance)/dbu), snap((by + anchorDistance)/dbu),
                                     snap((bx + w - anchorDistance)/dbu), snap((by + h - anchorDistance)/dbu)))
                                     
    if style in ["1A", "2A"]:
        pts = [pya.Point(snap(baseWidth/dbu), snap(baseHeight/2.0/dbu))]
        startX = baseWidth + length1 + width / 2.0
        pts.append(pya.Point(snap(startX/dbu), snap(baseHeight/2.0/dbu)))
        for i in range(num_periods):
            x = i * 2.0 * pitch + startX
            pts.append(pya.Point(snap(x/dbu), snap((baseHeight / 2.0 + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap((baseHeight / 2.0 + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap((baseHeight / 2.0 - amplitude)/dbu)))
            pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap((baseHeight / 2.0 - amplitude)/dbu)))
            pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap(baseHeight/2.0/dbu)))
        endX = (num_periods - 1) * 2.0 * pitch + startX + 2.0 * pitch + length2 + width / 2.0
        pts.append(pya.Point(snap(endX/dbu), snap(baseHeight/2.0/dbu)))
        
        path = pya.Path(pts, snap(width/dbu))
        r_struct.insert(path.simple_polygon())
        r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
        add_anc(0, 0, baseWidth, baseHeight)
        
        if style == "2A":
            r_struct.insert(pya.Box(snap(endX/dbu), 0, snap((endX + baseWidth)/dbu), snap(baseHeight/dbu)))
            add_anc(endX, 0, baseWidth, baseHeight)
            
    elif style in ["1B", "2B"]:
        pts = [pya.Point(snap(baseWidth/dbu), snap(width/2.0/dbu))]
        startX = baseWidth + length1 + width / 2.0
        pts.append(pya.Point(snap(startX/dbu), snap(width/2.0/dbu)))
        for i in range(num_periods):
            x = i * 2.0 * pitch + startX
            pts.append(pya.Point(snap(x/dbu), snap((width / 2.0 + 2.0 * amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap((width / 2.0 + 2.0 * amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap(width/2.0/dbu)))
            pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap(width/2.0/dbu)))
        endX = (num_periods - 1) * 2.0 * pitch + startX + 2.0 * pitch + length2 + width / 2.0 - pitch
        pts.append(pya.Point(snap(endX/dbu), snap(width/2.0/dbu)))
        
        path = pya.Path(pts, snap(width/dbu))
        r_struct.insert(path.simple_polygon())
        r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
        add_anc(0, 0, baseWidth, baseHeight)
        
        if style == "2B":
            r_struct.insert(pya.Box(snap(endX/dbu), 0, snap((endX + baseWidth)/dbu), snap(baseHeight/dbu)))
            add_anc(endX, 0, baseWidth, baseHeight)
            
    elif style == "2C":
        pts = [pya.Point(snap((baseWidth/2.0)/dbu), snap(baseHeight/dbu))]
        startX = baseWidth / 2.0
        startY = baseHeight + length1 + width / 2.0
        pts.append(pya.Point(snap(startX/dbu), snap(startY/dbu)))
        for i in range(num_periods):
            x = i * 2.0 * pitch + startX
            pts.append(pya.Point(snap(x/dbu), snap((startY + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap((startY + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap(startY/dbu)))
            pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap(startY/dbu)))
            pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap((startY + amplitude)/dbu)))
        endX = (num_periods - 1) * 2.0 * pitch + startX + 2.0 * pitch
        endY = startY + amplitude + length2
        pts.append(pya.Point(snap(endX/dbu), snap(endY/dbu)))
        
        path = pya.Path(pts, snap(width/dbu))
        r_struct.insert(path.simple_polygon())
        r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
        add_anc(0, 0, baseWidth, baseHeight)
        
        r_struct.insert(pya.Box(snap((endX - baseWidth/2.0)/dbu), snap(endY/dbu), snap((endX + baseWidth/2.0)/dbu), snap((endY + baseHeight)/dbu)))
        add_anc(endX - baseWidth/2.0, endY, baseWidth, baseHeight)
        
    elif style == "2D":
        pts = [pya.Point(snap((baseWidth/2.0)/dbu), snap(baseHeight/dbu))]
        startX = baseWidth / 2.0
        startY = baseHeight + length1 + width / 2.0
        pts.append(pya.Point(snap(startX/dbu), snap(startY/dbu)))
        for i in range(num_periods):
            x = i * 2.0 * pitch + startX
            pts.append(pya.Point(snap(x/dbu), snap((startY + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap((startY + amplitude)/dbu)))
            pts.append(pya.Point(snap((x + pitch)/dbu), snap(startY/dbu)))
            if i != num_periods - 1:
                pts.append(pya.Point(snap((x + 2.0 * pitch)/dbu), snap(startY/dbu)))
            else:
                pts.append(pya.Point(snap((x + pitch)/dbu), snap((baseHeight + length1 - length2)/dbu)))
        endX = (num_periods - 1) * 2.0 * pitch + startX + pitch - baseWidth / 2.0
        endY = length1 - length2  # the pad is at the end of the leg
        
        path = pya.Path(pts, snap(width/dbu))
        r_struct.insert(path.simple_polygon())
        r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
        add_anc(0, 0, baseWidth, baseHeight)
        
        r_struct.insert(pya.Box(snap(endX/dbu), snap(endY/dbu), snap((endX + baseWidth)/dbu), snap((endY + baseHeight)/dbu)))
        add_anc(endX, endY, baseWidth, baseHeight)
        
    elif style in ["2E", "2F", "2G", "2H", "2I", "2J"]:
        halfwayPoint = (pitch + width) / 2.0
        if style == "2E":
            r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
            add_anc(0, 0, baseWidth, baseHeight)
            startX = baseWidth + length1
            startY = baseHeight / 2.0 - width / 2.0
            r_struct.insert(pya.Box(snap(baseWidth/dbu), snap(startY/dbu), snap((baseWidth + length1)/dbu), snap((startY + width)/dbu)))
            
            meander = pya.Region(pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + width)/dbu), snap((startY + amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + halfwayPoint, startY + amplitude + width, pitch/2.0, width, 0.0, 180.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch)/dbu), snap((startY - amplitude - width)/dbu), snap((startX + pitch + width)/dbu), snap((startY + amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + pitch + halfwayPoint, startY - amplitude - width, pitch/2.0, width, 180.0, 360.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch * 2.0)/dbu), snap((startY - amplitude - width)/dbu), snap((startX + pitch * 2.0 + width)/dbu), snap((startY + width)/dbu)))
            
            for i in range(num_periods):
                temp = meander.dup().transform(pya.Trans(snap((i * 2.0 * pitch)/dbu), 0))
                r_struct.insert(temp)
                
            lastElement = num_periods * 2.0 * pitch + startX
            r_struct.insert(pya.Box(snap(lastElement/dbu), snap(startY/dbu), snap((lastElement + length2 + width)/dbu), snap((startY + width)/dbu)))
            r_struct.insert(pya.Box(snap((lastElement + length2 + width)/dbu), snap((startY - baseHeight/2.0 + width/2.0)/dbu), snap((lastElement + length2 + width + baseWidth)/dbu), snap((startY + baseHeight/2.0 + width/2.0)/dbu)))
            add_anc(lastElement + width + length2, startY - baseHeight/2.0 + width/2.0, baseWidth, baseHeight)
            
        elif style == "2F":
            r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
            add_anc(0, 0, baseWidth, baseHeight)
            r_struct.insert(pya.Box(snap(baseWidth/dbu), 0, snap((baseWidth + length1)/dbu), snap(width/dbu)))
            startX = baseWidth + length1
            
            meander = pya.Region(pya.Box(snap(startX/dbu), 0, snap((startX + width)/dbu), snap((amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + halfwayPoint, amplitude + width, pitch/2.0, width, 0.0, 180.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch)/dbu), 0, snap((startX + pitch + width)/dbu), snap((amplitude + width)/dbu)))
            
            for i in range(num_periods):
                if i != num_periods - 1:
                    r_struct.insert(draw_torus_arc(dbu, i * 2.0 * pitch + startX + pitch + halfwayPoint, 0.0, pitch/2.0, width, 180.0, 360.0, num_sides))
                temp = meander.dup().transform(pya.Trans(snap((i * 2.0 * pitch)/dbu), 0))
                r_struct.insert(temp)
                
            startX_end = startX + num_periods * 2.0 * pitch - pitch
            r_struct.insert(pya.Box(snap(startX_end/dbu), 0, snap((startX_end + length2 + width)/dbu), snap(width/dbu)))
            r_struct.insert(pya.Box(snap((startX_end + length2 + width)/dbu), 0, snap((startX_end + length2 + width + baseWidth)/dbu), snap(baseHeight/dbu)))
            add_anc(startX_end + length2 + width, 0, baseWidth, baseHeight)
            
        elif style == "2G":
            r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
            add_anc(0, 0, baseWidth, baseHeight)
            startX = baseWidth / 2.0 - width / 2.0
            startY = baseHeight + length1
            r_struct.insert(pya.Box(snap(startX/dbu), snap(baseHeight/dbu), snap((startX + width)/dbu), snap(startY/dbu)))
            
            meander = pya.Region(pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + width)/dbu), snap((startY + amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + halfwayPoint, startY + amplitude + width, pitch/2.0, width, 0.0, 180.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch)/dbu), snap(startY/dbu), snap((startX + pitch + width)/dbu), snap((startY + amplitude + width)/dbu)))
            
            for i in range(num_periods):
                r_struct.insert(draw_torus_arc(dbu, i * 2.0 * pitch + startX + pitch + halfwayPoint, startY, pitch/2.0, width, 180.0, 360.0, num_sides))
                temp = meander.dup().transform(pya.Trans(snap((i * 2.0 * pitch)/dbu), 0))
                r_struct.insert(temp)
                
            lastX = startX + num_periods * 2.0 * pitch
            r_struct.insert(pya.Box(snap(lastX/dbu), snap(startY/dbu), snap((lastX + width)/dbu), snap((startY + amplitude + width)/dbu)))
            r_struct.insert(pya.Box(snap(lastX/dbu), snap((startY + amplitude)/dbu), snap((lastX + width)/dbu), snap((startY + amplitude + length2 + width)/dbu)))
            r_struct.insert(pya.Box(snap((lastX - baseWidth/2.0 + width/2.0)/dbu), snap((startY + amplitude + length2)/dbu), snap((lastX + baseWidth/2.0 + width/2.0)/dbu), snap((startY + amplitude + length2 + baseHeight)/dbu)))
            add_anc(lastX - baseWidth/2.0 + width/2.0, startY + amplitude + length2, baseWidth, baseHeight)
            
        elif style == "2H":
            r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
            add_anc(0, 0, baseWidth, baseHeight)
            startX = baseWidth / 2.0 - width / 2.0
            startY = baseHeight + length1
            r_struct.insert(pya.Box(snap(startX/dbu), snap(baseHeight/dbu), snap((startX + width)/dbu), snap(startY/dbu)))
            
            meander = pya.Region(pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + width)/dbu), snap((startY + amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + halfwayPoint, startY + amplitude + width, pitch/2.0, width, 0.0, 180.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch)/dbu), snap(startY/dbu), snap((startX + pitch + width)/dbu), snap((startY + amplitude + width)/dbu)))
            
            for i in range(num_periods):
                if i != num_periods - 1:
                    r_struct.insert(draw_torus_arc(dbu, i * 2.0 * pitch + startX + pitch + halfwayPoint, startY, pitch/2.0, width, 180.0, 360.0, num_sides))
                temp = meander.dup().transform(pya.Trans(snap((i * 2.0 * pitch)/dbu), 0))
                r_struct.insert(temp)
                
            startX_end = startX + num_periods * 2.0 * pitch - pitch
            endY = length1 - length2  # the pad is at the end of the leg
            r_struct.insert(pya.Box(snap(startX_end/dbu), snap((endY + baseHeight)/dbu), snap((startX_end + width)/dbu), snap((startY + width)/dbu)))
            r_struct.insert(pya.Box(snap((startX_end - baseWidth/2.0 + width/2.0)/dbu), snap(endY/dbu), snap((startX_end + baseWidth/2.0 + width/2.0)/dbu), snap((endY + baseHeight)/dbu)))
            add_anc(startX_end - baseWidth/2.0 + width/2.0, endY, baseWidth, baseHeight)
            
        elif style in ["2I", "2J"]:
            radius = diameter # as in java
            diam_total = 2.0 * radius
            r_struct.insert(draw_ellipse(dbu, radius, radius, radius, radius, num_sides))
            r_struct.insert(pya.Box(snap((radius - width/2.0)/dbu), snap((diam_total - width)/dbu), snap((radius + width/2.0)/dbu), snap((diam_total + width + length1)/dbu)))
            
            startX = radius - width/2.0
            startY = diam_total + length1 + width
            
            meander = pya.Region(pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + width)/dbu), snap((startY + amplitude + width)/dbu)))
            meander.insert(draw_torus_arc(dbu, startX + halfwayPoint, startY + amplitude + width, pitch/2.0, width, 0.0, 180.0, num_sides))
            meander.insert(pya.Box(snap((startX + pitch)/dbu), snap(startY/dbu), snap((startX + pitch + width)/dbu), snap((startY + amplitude + width)/dbu)))
            
            for i in range(num_periods):
                if style == "2I" or i != num_periods - 1:
                    r_struct.insert(draw_torus_arc(dbu, i * 2.0 * pitch + startX + pitch + halfwayPoint, startY, pitch/2.0, width, 180.0, 360.0, num_sides))
                temp = meander.dup().transform(pya.Trans(snap((i * 2.0 * pitch)/dbu), 0))
                r_struct.insert(temp)
                
            if style == "2I":
                lastX = startX + num_periods * 2.0 * pitch
                r_struct.insert(pya.Box(snap(lastX/dbu), snap(startY/dbu), snap((lastX + width)/dbu), snap((startY + amplitude + width)/dbu)))
                r_struct.insert(pya.Box(snap(lastX/dbu), snap((startY + amplitude)/dbu), snap((lastX + width)/dbu), snap((startY + amplitude + length2 + width)/dbu)))
                r_struct.insert(draw_ellipse(dbu, lastX + width/2.0, startY + amplitude + length2 + radius, radius, radius, num_sides))
                
                # Align to center (0,0) as in java translation
                r_struct.transform(pya.Trans(snap(-radius/dbu), snap(-radius/dbu)))
                
                # Anchors
                anchors_ellipse = pya.Region(draw_ellipse(dbu, radius, radius, radius - anchorDistance, radius - anchorDistance, num_sides))
                temp_anc = anchors_ellipse.dup().transform(pya.Trans(snap((lastX + width/2.0 - radius)/dbu), snap((startY + amplitude + length2)/dbu)))
                anchors_ellipse.insert(temp_anc)
                anchors_ellipse.transform(pya.Trans(snap(-radius/dbu), snap(-radius/dbu)))
                r_anchors = anchors_ellipse
            else: # 2J
                startX_end = startX + num_periods * 2.0 * pitch - pitch
                endY = length1 - length2  # the pad is at the end of the leg
                r_struct.insert(pya.Box(snap(startX_end/dbu), snap((endY + diam_total - width)/dbu), snap((startX_end + width)/dbu), snap(startY/dbu)))
                r_struct.insert(draw_ellipse(dbu, startX_end + width/2.0, endY + radius, radius, radius, num_sides))
                
                r_struct.transform(pya.Trans(snap(-radius/dbu), snap(-radius/dbu)))
                
                anchors_ellipse = pya.Region(draw_ellipse(dbu, radius, radius, radius - anchorDistance, radius - anchorDistance, num_sides))
                temp_anc = anchors_ellipse.dup().transform(pya.Trans(snap((startX_end + width/2.0 - radius)/dbu), snap(endY/dbu)))
                anchors_ellipse.insert(temp_anc)
                anchors_ellipse.transform(pya.Trans(snap(-radius/dbu), snap(-radius/dbu)))
                r_anchors = anchors_ellipse
                
    r_struct.merge()
    r_anchors.merge()
    return r_struct, r_anchors

# 24. Coupled Arrays
def draw_coupled_array(style, dbu, numElements, L1, W1a, W1b, L2, W2a, W2b, space, lowerSpace, hOverlap, hElectrode, lengthSide, LB, HB, diameter, numSides, layerFront, layerBack, layerMetal, ISELECTRODE=False):
    front = pya.Region()
    metal = pya.Region()
    back = pya.Region()
    
    def get_circle(cx, cy, r):
        return draw_ellipse(dbu, cx, cy, r, r, numSides)
        
    def get_trap_beam(Wa, Wb, L, top):
        """The left end of the base, which is Wa wide, is at x = 0."""
        base, tip = (snap(L/dbu), 0) if top else (0, snap(L/dbu))
        return pya.Region(pya.Polygon([
            pya.Point(0, base),
            pya.Point(snap(Wa/dbu), base),
            pya.Point(snap((Wa + Wb)/2.0/dbu), tip),
            pya.Point(snap((Wa - Wb)/2.0/dbu), tip)
        ]))

    def get_side_electrode(L, Wa, Wb, hOver, lenSide, left):
        """Beside the first or last lever, along its edge, outside of the array. The end near the lever is at x = 0 below."""
        slope = snap(hOver * (Wa - Wb) / (2.0 * L) / dbu)
        length = snap((-lenSide if left else lenSide)/dbu)
        top = snap(hOver/dbu)
        return pya.Region(pya.Polygon([
            pya.Point(0, 0), pya.Point(length, 0), pya.Point(length + slope, top), pya.Point(slope, top)]))

    if style == "Rect":
        leverBottom = pya.Region(pya.Box(0, 0, snap(W1a/dbu), snap(L1/dbu)))
        leverTop = pya.Region(pya.Box(0, 0, snap(W2a/dbu), snap(L2/dbu)))
        sideElectrode = pya.Region(pya.Box(0, 0, snap(lengthSide/dbu), snap(hOverlap/dbu)))
        
        electrodeLength = numElements * (2.0 * space + W1a + W2a) + space
        front.insert(pya.Box(0, 0, snap(electrodeLength/dbu), snap(hElectrode/dbu)))
        front.insert(pya.Box(0, snap((hElectrode + L1 + L2 - hOverlap)/dbu), snap(electrodeLength/dbu), snap((hElectrode + L1 + L2 - hOverlap + hElectrode)/dbu)))
        
        for i in range(numElements):
            pitch_shift = i * (2.0 * space + W1a + W2a)
            temp = leverBottom.dup().transform(pya.Trans(snap((pitch_shift + 2.0 * space + W2a)/dbu), snap(hElectrode/dbu)))
            front.insert(temp)
            metal.insert(get_circle(pitch_shift + 2.0 * space + W2a + W1a / 2.0, hElectrode + L1 - hOverlap / 2.0, diameter / 2.0))
            
            temp = leverTop.dup().transform(pya.Trans(snap((pitch_shift + space)/dbu), snap((L1 - hOverlap + hElectrode)/dbu)))
            front.insert(temp)
            metal.insert(get_circle(pitch_shift + space + W2a / 2.0, L1 - hOverlap / 2.0 + hElectrode, diameter / 2.0))
            
        front.insert(sideElectrode.dup().transform(pya.Trans(snap(electrodeLength/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        front.insert(sideElectrode.dup().transform(pya.Trans(snap(-lengthSide/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        
        back = pya.Region(create_back_side_path(dbu, L1, L2, hOverlap, electrodeLength, hElectrode, LB, HB))
        
    elif style == "RT2":
        topElectrode = pya.Region(pya.Box(0, 0, snap((2.0 * lengthSide + W2a)/dbu), snap(hElectrode/dbu)))
        botElectrode = pya.Region(pya.Box(0, 0, snap((2.0 * lengthSide + W1a)/dbu), snap(hElectrode/dbu)))
        
        botElectrode.insert(get_trap_beam(W1a, W1b, L1, False).transform(pya.Trans(snap(lengthSide/dbu), snap(hElectrode/dbu))))
        topElectrode.insert(get_trap_beam(W2a, W2b, L2, True).transform(pya.Trans(snap(lengthSide/dbu), snap(-L2/dbu))))
        
        d1 = (W1a - W1b) / 2.0
        d2 = (W2a - W2b) / 2.0
        x1 = d1 * hOverlap / L1
        x2 = d2 * hOverlap / L2
        xOffset = x1 if x1 >= x2 else x2
        centerOffset = (W2a - W1a) / 2.0
        pitch = 2.0 * lengthSide + W1a + lowerSpace
        botOffset = W2b / 2.0 + W1b / 2.0 + space + centerOffset + xOffset
        
        FRONT_all = pya.Region()
        METAL_all = pya.Region()
        
        front_single = botElectrode.dup().transform(pya.Trans(snap(botOffset/dbu), 0))
        front_single.insert(topElectrode.dup().transform(pya.Trans(0, snap((L1 + L2 - hOverlap + hElectrode)/dbu))))
        
        metal_single = pya.Region()
        metal_single.insert(get_circle(W1a / 2.0 + lengthSide + botOffset, hElectrode + L1 - hOverlap / 2.0, diameter / 2.0))
        metal_single.insert(get_circle(W2a / 2.0 + lengthSide, hOverlap / 2.0 - L2 + L1 + L2 - hOverlap + hElectrode, diameter / 2.0))
        
        for i in range(numElements):
            shift = snap((i * pitch)/dbu)
            FRONT_all.insert(front_single.dup().transform(pya.Trans(shift, 0)))
            METAL_all.insert(metal_single.dup().transform(pya.Trans(shift, 0)))
            
        front = FRONT_all
        metal = METAL_all
        
        shiftPitch = 0.0 if ISELECTRODE else lowerSpace
        # As in the original of NIST: botOffset is the shift of the lower electrodes, which end after the upper ones
        total_len = numElements * pitch - shiftPitch + botOffset
        back_raw = create_back_side_path(dbu, L1, L2, hOverlap, total_len, hElectrode, LB, HB)
        back = pya.Region(back_raw)
        
        trans_offset = pya.Trans(snap(-botOffset/dbu), 0)
        front.transform(trans_offset)
        metal.transform(trans_offset)
        back.transform(trans_offset)
        
    elif style == "RT3":
        d1 = (W1a - W1b) / 2.0
        e1 = (1.0 - hOverlap / L1) * d1
        d2 = (W2a - W2b) / 2.0
        e2 = (1.0 - hOverlap / L2) * d2
        LeBot = 4.0 * space + 4.0 * d2 + 2.0 * W2b + W1b - 2.0 * e2
        LeTop = LeBot + lowerSpace if ISELECTRODE else LeBot
        pitch = LeBot + lowerSpace
        pxLower = 2.0 * space + d2 + W2b - e1
        qxTop = LeBot - space - W2a
        
        leverBottom = get_trap_beam(W1a, W1b, L1, False)
        leverTop = get_trap_beam(W2a, W2b, L2, True)
        
        topElectrode = pya.Region(pya.Box(0, 0, snap(LeTop/dbu), snap(hElectrode/dbu)))
        botElectrode = pya.Region(pya.Box(0, 0, snap(LeBot/dbu), snap(hElectrode/dbu)))
        
        botElectrode.insert(leverBottom.dup().transform(pya.Trans(snap(pxLower/dbu), snap(hElectrode/dbu))))
        topElectrode.insert(leverTop.dup().transform(pya.Trans(snap(space/dbu), snap(-L2/dbu))))
        topElectrode.insert(leverTop.dup().transform(pya.Trans(snap(qxTop/dbu), snap(-L2/dbu))))
        
        front_single = botElectrode.dup()
        front_single.insert(topElectrode.dup().transform(pya.Trans(0, snap((L1 + L2 - hOverlap + hElectrode)/dbu))))
        
        metal_single = pya.Region()
        metal_single.insert(get_circle(W1a / 2.0 + pxLower, L1 - hOverlap / 2.0 + hElectrode, diameter / 2.0))
        metal_single.insert(get_circle(W2a / 2.0 + space, hOverlap / 2.0 - L2 + L1 + L2 - hOverlap + hElectrode, diameter / 2.0))
        metal_single.insert(get_circle(W2a / 2.0 + qxTop, hOverlap / 2.0 - L2 + L1 + L2 - hOverlap + hElectrode, diameter / 2.0))
        
        FRONT_all = pya.Region()
        METAL_all = pya.Region()
        for i in range(numElements):
            shift = snap((i * pitch)/dbu)
            FRONT_all.insert(front_single.dup().transform(pya.Trans(shift, 0)))
            METAL_all.insert(metal_single.dup().transform(pya.Trans(shift, 0)))
            
        front = FRONT_all
        metal = METAL_all
        
        shiftPitch = 0.0 if ISELECTRODE else lowerSpace
        total_len = numElements * pitch - shiftPitch
        back = pya.Region(create_back_side_path(dbu, L1, L2, hOverlap, total_len, hElectrode, LB, HB))
        
    elif style == "TrapVLW":
        leverBottom = get_trap_beam(W1a, W1b, L1, False)
        leverTop = get_trap_beam(W2a, W2b, L2, True)
        d = (L1 - hOverlap) * (W1a - W1b) / (2.0 * L1)
        pitch = W1a + W2b + 2.0 * space - 2.0 * d
        electrodeLength = space + (numElements - 1) * pitch + W1a - d + space + W2b + (W2a - W2b) / 2.0 + space
        
        front.insert(pya.Box(0, 0, snap(electrodeLength/dbu), snap(hElectrode/dbu)))
        front.insert(pya.Box(0, snap((L1 + L2 - hOverlap + hElectrode)/dbu), snap(electrodeLength/dbu), snap((L1 + L2 - hOverlap + 2.0*hElectrode)/dbu)))
        
        metal.insert(get_circle(space + W1a/2.0, hElectrode + L1 - hOverlap/2.0, diameter/2.0))
        
        e = electrodeLength - W2a - space - (numElements - 1) * pitch
        for i in range(numElements):
            shift = i * pitch
            front.insert(leverBottom.dup().transform(pya.Trans(snap((shift + space)/dbu), snap(hElectrode/dbu))))
            metal.insert(get_circle(shift + space + W1a/2.0, hElectrode + L1 - hOverlap/2.0, diameter/2.0))
            
            front.insert(leverTop.dup().transform(pya.Trans(snap((shift + e)/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
            metal.insert(get_circle(shift + e + W2a/2.0, L1 - hOverlap/2.0 + hElectrode, diameter/2.0))
            
        sideElectrodeLeft = get_side_electrode(L1, W1a, W1b, hOverlap, lengthSide, True)
        sideElectrodeRight = get_side_electrode(L2, W2a, W2b, hOverlap, lengthSide, False)
        
        dPrime = (W2a - W2b) / 2.0
        front.insert(sideElectrodeLeft.dup().transform(pya.Trans(snap(d/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        front.insert(sideElectrodeRight.dup().transform(pya.Trans(snap((electrodeLength - dPrime)/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        
        back = pya.Region(create_back_side_path(dbu, L1, L2, hOverlap, electrodeLength, hElectrode, LB, HB))
        
    elif style == "TrapCONST":
        leverBottom = get_trap_beam(W1a, W1b, L1, False)
        leverTop = get_trap_beam(W1a, W1b, L1, True)
        d = (L1 - hOverlap) * (W1a - W1b) / (2.0 * L1)
        pitch = W1a + W1b + 2.0 * space - 2.0 * d
        electrodeLength = space + (numElements - 1) * pitch + W1a - d + space + W1b + (W1a - W1b) / 2.0 + space
        
        front.insert(pya.Box(0, 0, snap(electrodeLength/dbu), snap(hElectrode/dbu)))
        front.insert(pya.Box(0, snap((L1 + L1 - hOverlap + hElectrode)/dbu), snap(electrodeLength/dbu), snap((L1 + L1 - hOverlap + 2.0*hElectrode)/dbu)))
        
        metal.insert(get_circle(space + W1a/2.0, hElectrode + L1 - hOverlap/2.0, diameter/2.0))
        
        e = electrodeLength - W1a - space - (numElements - 1) * pitch
        for i in range(numElements):
            shift = i * pitch
            front.insert(leverBottom.dup().transform(pya.Trans(snap((shift + space)/dbu), snap(hElectrode/dbu))))
            metal.insert(get_circle(shift + space + W1a/2.0, hElectrode + L1 - hOverlap/2.0, diameter/2.0))
            
            front.insert(leverTop.dup().transform(pya.Trans(snap((shift + e)/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
            metal.insert(get_circle(shift + e + W1a/2.0, L1 - hOverlap/2.0 + hElectrode, diameter/2.0))
            
        sideElectrodeLeft = get_side_electrode(L1, W1a, W1b, hOverlap, lengthSide, True)
        sideElectrodeRight = get_side_electrode(L1, W1a, W1b, hOverlap, lengthSide, False)
        
        dPrime = (W1a - W1b) / 2.0
        front.insert(sideElectrodeLeft.dup().transform(pya.Trans(snap(d/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        front.insert(sideElectrodeRight.dup().transform(pya.Trans(snap((electrodeLength - dPrime)/dbu), snap((L1 - hOverlap + hElectrode)/dbu))))
        
        back = pya.Region(create_back_side_path(dbu, L1, L1, hOverlap, electrodeLength, hElectrode, LB, HB))
        
    front.merge()
    metal.merge()
    back.merge()
    return front, metal, back

# helper: backside path with bezier curves
def create_back_side_path(dbu, L1, L2, hOverlap, electrodeLength, hElectrode, LB, HB):
    top = L1 + L2 - hOverlap
    pts = []
    
    pts.append(pya.DPoint(0.0, 0.0))
    pts.append(pya.DPoint(electrodeLength, 0.0))
    
    bez = compute_bezier_pts(electrodeLength, 0.0, electrodeLength + LB / 2.0, 0.0, electrodeLength + LB, HB / 2.0, electrodeLength + LB, HB, 16)
    pts += [pya.DPoint(p[0], p[1]) for p in bez[1:]]
    
    pts.append(pya.DPoint(electrodeLength + LB, top + HB))
    
    bez = compute_bezier_pts(electrodeLength + LB, top + HB, electrodeLength + LB, top + 1.5 * HB, electrodeLength + LB / 2.0, top + 2.0 * HB, electrodeLength, top + 2.0 * HB, 16)
    pts += [pya.DPoint(p[0], p[1]) for p in bez[1:]]
    
    pts.append(pya.DPoint(0.0, top + 2.0 * HB))
    
    bez = compute_bezier_pts(0.0, top + 2.0 * HB, -LB / 2.0, top + 2.0 * HB, -LB, top + 1.5 * HB, -LB, top + HB, 16)
    pts += [pya.DPoint(p[0], p[1]) for p in bez[1:]]
    
    pts.append(pya.DPoint(-LB, HB))
    
    bez = compute_bezier_pts(-LB, HB, -LB, HB / 2.0, -LB / 2.0, 0.0, 0.0, 0.0, 16)
    pts += [pya.DPoint(p[0], p[1]) for p in bez[1:]]
    
    pts_trans = [pya.Point(snap(p.x/dbu), snap((p.y + hElectrode - HB)/dbu)) for p in pts]
    return pya.Polygon(pts_trans)


def draw_gear_t(layout, rad, width, height, numGears, triangleL, numSides):
    dbu = layout.dbu
    region = pya.Region()
    
    # Inner circle
    inner_pts = []
    for i in range(numSides):
        angle = i * 2.0 * math.pi / numSides
        inner_pts.append(pya.Point(snap(rad * math.cos(angle)/dbu), snap(rad * math.sin(angle)/dbu)))
    region.insert(pya.Polygon(inner_pts))
    
    # Teeth
    pts_tooth = [
        pya.Point(0, snap(-height / 2.0 / dbu)),
        pya.Point(snap((rad + width)/dbu), snap(-height / 2.0 / dbu)),
        pya.Point(snap((rad + width + triangleL)/dbu), 0),
        pya.Point(snap((rad + width)/dbu), snap(height / 2.0 / dbu)),
        pya.Point(0, snap(height / 2.0 / dbu))
    ]
    tooth_poly = pya.Polygon(pts_tooth)
    tooth_region = pya.Region(tooth_poly)
    
    dTheta = 2.0 * math.pi / numGears
    for i in range(numGears):
        temp = tooth_region.dup()
        temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
        region.insert(temp)
        
    region.merge()
    return region


def draw_circular_spring(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, anchorDistance):
    dbu = layout.dbu
    region = pya.Region()
    
    # 1. Inner Hub disk
    hub_pts = []
    for i in range(numSides):
        angle = i * 2.0 * math.pi / numSides
        hub_pts.append(pya.Point(snap(radiusCenterHub * math.cos(angle) / dbu), snap(radiusCenterHub * math.sin(angle) / dbu)))
    region.insert(pya.Polygon(hub_pts))
    
    # 2. Outer Ring Torus
    r_outer_ring_in = radiusRing - widthRing / 2.0
    r_outer_ring_out = radiusRing + widthRing / 2.0
    ring_pts = []
    for i in range(numSides):
        angle = i * 2.0 * math.pi / numSides
        ring_pts.append(pya.Point(snap(r_outer_ring_out * math.cos(angle) / dbu), snap(r_outer_ring_out * math.sin(angle) / dbu)))
    ring_poly = pya.Polygon(ring_pts)
    
    ring_hole_pts = []
    for i in range(numSides):
        angle = i * 2.0 * math.pi / numSides
        ring_hole_pts.append(pya.Point(snap(r_outer_ring_in * math.cos(angle) / dbu), snap(r_outer_ring_in * math.sin(angle) / dbu)))
    ring_poly.insert_hole(ring_hole_pts)
    region.insert(ring_poly)
    
    # 3. Curved Spokes
    rad_beam = (radiusRing - (radiusCenterHub - width / 2.0)) / 2.0
    r_beam_in = rad_beam - width / 2.0
    r_beam_out = rad_beam + width / 2.0
    
    # Semicircle torus segment (0 to 180 degrees)
    beam_pts = []
    n_beam_pts = numSides // 2
    for i in range(n_beam_pts + 1):
        angle = i * math.pi / n_beam_pts
        beam_pts.append(pya.Point(snap(r_beam_out * math.cos(angle) / dbu), snap(r_beam_out * math.sin(angle) / dbu)))
    for i in range(n_beam_pts, -1, -1):
        angle = i * math.pi / n_beam_pts
        beam_pts.append(pya.Point(snap(r_beam_in * math.cos(angle) / dbu), snap(r_beam_in * math.sin(angle) / dbu)))
        
    shift_x = snap((radiusRing - rad_beam) / dbu)
    shifted_beam_pts = [pya.Point(pt.x + shift_x, pt.y) for pt in beam_pts]
    
    for i in range(numElements):
        rot_angle = (i * 2.0) * math.pi / numElements
        cos_a = math.cos(rot_angle)
        sin_a = math.sin(rot_angle)
        
        rotated_pts = []
        for pt in shifted_beam_pts:
            rx = pt.x * cos_a - pt.y * sin_a
            ry = pt.x * sin_a + pt.y * cos_a
            rotated_pts.append(pya.Point(snap(rx), snap(ry)))
        region.insert(pya.Polygon(rotated_pts))
        
    # 4. Anchor disk
    anchor_region = pya.Region()
    r_anchor = radiusCenterHub - anchorDistance
    anchor_pts = []
    for i in range(numSides):
        angle = i * 2.0 * math.pi / numSides
        anchor_pts.append(pya.Point(snap(r_anchor * math.cos(angle) / dbu), snap(r_anchor * math.sin(angle) / dbu)))
    anchor_region.insert(pya.Polygon(anchor_pts))
    
    return region, anchor_region


def draw_straight_spring(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, anchorDistance):
    dbu = layout.dbu
    region = pya.Region()
    
    # Hub circle
    hub_poly = draw_ellipse(dbu, 0.0, 0.0, radiusCenterHub, radiusCenterHub, numSides)
    region.insert(hub_poly)
    
    # Outer ring torus
    ring_poly = draw_ellipse(dbu, 0.0, 0.0, radiusRing + widthRing/2.0, radiusRing + widthRing/2.0, numSides)
    ring_hole = draw_ellipse(dbu, 0.0, 0.0, radiusRing - widthRing/2.0, radiusRing - widthRing/2.0, numSides)
    region.insert(pya.Region(ring_poly) - pya.Region(ring_hole))
    
    # Spokes (straight beams)
    beam_box = pya.Box(0, snap(-width/2.0/dbu), snap(radiusRing/dbu), snap(width/2.0/dbu))
    beam_reg = pya.Region(beam_box)
    
    dTheta = 2.0 * math.pi / numElements
    for i in range(numElements):
        temp = beam_reg.dup()
        temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
        region.insert(temp)
        
    # Anchor circle
    r_anchor = radiusCenterHub - anchorDistance
    anchor_region = pya.Region(draw_ellipse(dbu, 0.0, 0.0, r_anchor, r_anchor, numSides))
    
    region.merge()
    anchor_region.merge()
    return region, anchor_region


def draw_straight_spring_electrodes(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, gap, electrodeWidth, numElectrodes, gapFraction, anchorElectrodeDistance, anchorDistance):
    dbu = layout.dbu
    # Base straight spring
    region, anchor_region = draw_straight_spring(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, anchorDistance)
    
    # Electrodes
    radiusElectrodeINNER = radiusRing + widthRing / 2.0 + gap
    radiusElectrodeMID = radiusElectrodeINNER + electrodeWidth / 2.0
    
    electrodes_poly = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID + electrodeWidth/2.0, radiusElectrodeMID + electrodeWidth/2.0, numSides)
    electrodes_hole = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID - electrodeWidth/2.0, radiusElectrodeMID - electrodeWidth/2.0, numSides)
    electrodes = pya.Region(electrodes_poly) - pya.Region(electrodes_hole)
    
    circumference = math.pi * 2.0 * radiusElectrodeINNER
    electrodeSegment = circumference / float(numElectrodes)
    theta_deg = (electrodeSegment * gapFraction) / radiusElectrodeINNER * (180.0 / math.pi)
    
    # Subtraction arc
    r_arc_out = radiusElectrodeINNER + electrodeWidth * 1.5
    arc = pya.Region(draw_torus_arc(dbu, 0.0, 0.0, r_arc_out, r_arc_out, -theta_deg / 2.0, theta_deg / 2.0, numSides))
    
    if gapFraction > 0.0 and gapFraction < 1.0:
        dTheta = 2.0 * math.pi / numElectrodes
        for i in range(numElectrodes):
            temp = arc.dup()
            temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
            electrodes -= temp
            
    region.insert(electrodes)
    
    # Anchor torus
    anchorTorus_poly = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID + (electrodeWidth/2.0 - anchorElectrodeDistance), radiusElectrodeMID + (electrodeWidth/2.0 - anchorElectrodeDistance), numSides)
    anchorTorus_hole = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID - (electrodeWidth/2.0 - anchorElectrodeDistance), radiusElectrodeMID - (electrodeWidth/2.0 - anchorElectrodeDistance), numSides)
    anchorTorus = pya.Region(anchorTorus_poly) - pya.Region(anchorTorus_hole)
    
    theta_anc_deg = (electrodeSegment * gapFraction + 2.0 * anchorElectrodeDistance) / radiusElectrodeINNER * (180.0 / math.pi)
    arc_anc = pya.Region(draw_torus_arc(dbu, 0.0, 0.0, r_arc_out, r_arc_out, -theta_anc_deg / 2.0, theta_anc_deg / 2.0, numSides))
    
    if gapFraction > 0.0 and gapFraction < 1.0:
        dTheta = 2.0 * math.pi / numElectrodes
        for i in range(numElectrodes):
            temp = arc_anc.dup()
            temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
            anchorTorus -= temp
            
    anchor_region.insert(anchorTorus)
    
    region.merge()
    anchor_region.merge()
    return region, anchor_region


def draw_circular_spring_electrode(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, gap, electrodeWidth, numElectrodes, gapFraction, anchorElectrodeDistance, anchorDistance):
    dbu = layout.dbu
    # Base circular spring
    region, anchor_region = draw_circular_spring(layout, layer_idx, anchor_layer_idx, width, radiusCenterHub, widthRing, radiusRing, numSides, numElements, anchorDistance)
    
    # Electrodes
    radiusElectrodeINNER = radiusRing + widthRing / 2.0 + gap
    radiusElectrodeMID = radiusElectrodeINNER + electrodeWidth / 2.0
    
    electrodes_poly = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID + electrodeWidth/2.0, radiusElectrodeMID + electrodeWidth/2.0, numSides)
    electrodes_hole = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID - electrodeWidth/2.0, radiusElectrodeMID - electrodeWidth/2.0, numSides)
    electrodes = pya.Region(electrodes_poly) - pya.Region(electrodes_hole)
    
    circumference = math.pi * 2.0 * radiusElectrodeINNER
    electrodeSegment = circumference / float(numElectrodes)
    theta_deg = (electrodeSegment * gapFraction) / radiusElectrodeINNER * (180.0 / math.pi)
    
    r_arc_out = radiusElectrodeINNER + electrodeWidth * 1.5
    arc = pya.Region(draw_torus_arc(dbu, 0.0, 0.0, r_arc_out, r_arc_out, -theta_deg / 2.0, theta_deg / 2.0, numSides))
    
    if gapFraction > 0.0 and gapFraction < 1.0:
        dTheta = 2.0 * math.pi / numElectrodes
        for i in range(numElectrodes):
            temp = arc.dup()
            temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
            electrodes -= temp
            
    region.insert(electrodes)
    
    # Anchor torus
    anchorTorus_poly = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID + (electrodeWidth/2.0 - anchorElectrodeDistance), radiusElectrodeMID + (electrodeWidth/2.0 - anchorElectrodeDistance), numSides)
    anchorTorus_hole = draw_ellipse(dbu, 0.0, 0.0, radiusElectrodeMID - (electrodeWidth/2.0 - anchorElectrodeDistance), radiusElectrodeMID - (electrodeWidth/2.0 - anchorElectrodeDistance), numSides)
    anchorTorus = pya.Region(anchorTorus_poly) - pya.Region(anchorTorus_hole)
    
    theta_anc_deg = (electrodeSegment * gapFraction + 2.0 * anchorElectrodeDistance) / radiusElectrodeINNER * (180.0 / math.pi)
    arc_anc = pya.Region(draw_torus_arc(dbu, 0.0, 0.0, r_arc_out, r_arc_out, -theta_anc_deg / 2.0, theta_anc_deg / 2.0, numSides))
    
    if gapFraction > 0.0 and gapFraction < 1.0:
        dTheta = 2.0 * math.pi / numElectrodes
        for i in range(numElectrodes):
            temp = arc_anc.dup()
            temp.transform(pya.ICplxTrans(1.0, math.degrees(i * dTheta), False, 0, 0))
            anchorTorus -= temp
            
    anchor_region.insert(anchorTorus)
    
    region.merge()
    anchor_region.merge()
    return region, anchor_region


def draw_comb_drive_v1(layout, width1, width2, length1, length2, numElectrodes, pitch, baseHeight, baseLayer, anchorDistance, anchorLayer):
    dbu = layout.dbu
    r_top = pya.Region(pya.Box(0, snap(-baseHeight/dbu), snap(((numElectrodes - 1) * pitch + width1)/dbu), 0))
    r_anchor = pya.Region(pya.Box(snap(anchorDistance/dbu), snap((-baseHeight + anchorDistance)/dbu), snap(((numElectrodes - 1) * pitch + width1 - anchorDistance)/dbu), snap(-anchorDistance/dbu)))
    
    startX = 0.0
    startY = -baseHeight - length1
    for i in range(numElectrodes):
        r_top.insert(pya.Box(snap((i * pitch + startX)/dbu), snap(startY/dbu), snap((i * pitch + startX + width1)/dbu), snap((startY + length1)/dbu)))
        
    startX = pitch / 2.0
    startY = -baseHeight - 2.0 * length1 + length2
    r_bottom = pya.Region(pya.Box(snap(startX/dbu), snap((startY - width2)/dbu), snap((startX + (numElectrodes - 2) * pitch + width1)/dbu), snap(startY/dbu)))
    for i in range(numElectrodes - 1):
        r_bottom.insert(pya.Box(snap((i * pitch + startX)/dbu), snap(startY/dbu), snap((i * pitch + startX + width1)/dbu), snap((startY + length1)/dbu)))
        
    r_top.merge()
    r_bottom.merge()
    r_anchor.merge()
    return r_top, r_bottom, r_anchor


def draw_linear_drive_v1(layout, width1, length1, length2, length3, gap, numElectrodes, pitch, baseHeight, baseWidth, rotorPitch, anchorDistance):
    dbu = layout.dbu
    lengthTopElectrodes = (numElectrodes - 1) * pitch + baseWidth
    startX = -lengthTopElectrodes / 2.0 - length3
    
    r_middle = pya.Region(pya.Box(snap(startX/dbu), snap(-length2/2.0/dbu), snap(-startX/dbu), snap(length2/2.0/dbu)))
    
    startX = -lengthTopElectrodes / 2.0
    startY = length2 / 2.0 + length1 + gap
    
    electrode = pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + baseWidth)/dbu), snap((startY + baseHeight)/dbu))
    anchor = pya.Box(snap((startX + anchorDistance)/dbu), snap((startY + anchorDistance)/dbu), snap((startX + baseWidth - anchorDistance)/dbu), snap((startY + baseHeight - anchorDistance)/dbu))
    
    r_electrodes = pya.Region()
    r_anchors = pya.Region()
    
    for i in range(numElectrodes):
        shift_x = snap((i * pitch)/dbu)
        
        # Top pads
        r_electrodes.insert(electrode.moved(shift_x, 0))
        r_anchors.insert(anchor.moved(shift_x, 0))
        
        # Bottom pads
        shift_y = snap((-2.0 * startY - baseHeight)/dbu)
        r_electrodes.insert(electrode.moved(shift_x, shift_y))
        r_anchors.insert(anchor.moved(shift_x, shift_y))
        
    numMidFingers = count(lengthTopElectrodes / rotorPitch)
    for i in range(numMidFingers + 1):
        fx_start = i * rotorPitch - lengthTopElectrodes / 2.0
        # Upper fingers
        r_middle.insert(pya.Box(snap(fx_start/dbu), snap(length2/2.0/dbu), snap((fx_start + width1)/dbu), snap((length2/2.0 + length1)/dbu)))
        # Lower fingers
        r_middle.insert(pya.Box(snap(fx_start/dbu), snap((-length2/2.0 - length1)/dbu), snap((fx_start + width1)/dbu), snap(-length2/2.0/dbu)))
        
    r_electrodes.merge()
    r_anchors.merge()
    r_middle.merge()
    
    return r_electrodes, r_anchors, r_middle


def draw_dc_beam_torsional2(layout, width1, width2, width3, width4, length1, length2, length3, gap, baseHeight, baseWidth, anchorDistance):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchor = pya.Region()
    
    r_struct.insert(pya.Box(0, 0, snap(baseWidth/dbu), snap(baseHeight/dbu)))
    r_anchor.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseWidth - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
    
    startX = baseWidth
    startY = baseHeight / 2.0 - width3 / 2.0
    r_struct.insert(pya.Box(snap(startX/dbu), snap(startY/dbu), snap((startX + length3)/dbu), snap((startY + width3)/dbu)))
    
    frame_y_min = baseHeight / 2.0 - length1 / 2.0 - length2 - width4
    frame_y_max = baseHeight / 2.0 + length1 / 2.0 + length2 + width4
    startX += length3
    r_struct.insert(pya.Box(snap(startX/dbu), snap(frame_y_min/dbu), snap((startX + 2.0 * gap + 2.0 * width4 + width1)/dbu), snap(frame_y_max/dbu)))
    r_struct -= pya.Region(pya.Box(snap((startX + width4)/dbu), snap((frame_y_min + width4)/dbu), snap((startX + 2.0 * gap + width4 + width1)/dbu), snap((frame_y_max - width4)/dbu)))
    
    center_spring_x = startX + width4 + gap + width1 / 2.0 - width2 / 2.0
    r_struct.insert(pya.Box(snap(center_spring_x/dbu), snap(frame_y_min/dbu), snap((center_spring_x + width2)/dbu), snap(frame_y_max/dbu)))
    
    beam_x = center_spring_x + width2 / 2.0 - width1 / 2.0
    beam_y = frame_y_min + width4 + length2
    r_struct.insert(pya.Box(snap(beam_x/dbu), snap(beam_y/dbu), snap((beam_x + width1)/dbu), snap((beam_y + length1)/dbu)))
    
    right_conn_x = startX + 2.0 * gap + 2.0 * width4 + width1  # outside of the frame, as on the left
    right_conn_y = beam_y + length1 / 2.0 - width3 / 2.0
    r_struct.insert(pya.Box(snap(right_conn_x/dbu), snap(right_conn_y/dbu), snap((right_conn_x + length3)/dbu), snap((right_conn_y + width3)/dbu)))
    
    right_base_x = right_conn_x + length3
    right_base_y = right_conn_y + width3 / 2.0 - baseHeight / 2.0
    r_struct.insert(pya.Box(snap(right_base_x/dbu), snap(right_base_y/dbu), snap((right_base_x + baseWidth)/dbu), snap((right_base_y + baseHeight)/dbu)))
    r_anchor.insert(pya.Box(snap((right_base_x + anchorDistance)/dbu), snap((right_base_y + anchorDistance)/dbu), snap((right_base_x + baseWidth - anchorDistance)/dbu), snap((right_base_y + baseHeight - anchorDistance)/dbu)))
    
    r_struct.merge()
    r_anchor.merge()
    return r_struct, r_anchor


def draw_cantilever_single_generic(layout, style, width, length, widthTop, lengthTop, length2, length3, hollowW, triangleHeight, radius, gap, rX1, rY1, rX2, rY2, paddleW, paddleL, baseHeight, baseExtent, anchorDistance, length2_up=0.0):
    dbu = layout.dbu
    r_struct = pya.Region()
    r_anchor = pya.Region()
    
    def add_s_anchor(w, bh, be):
        if anchorDistance < be + w / 2.0:
            r_anchor.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((2.0 * be + w - anchorDistance)/dbu), snap((bh - anchorDistance)/dbu)))

    def add_pb_anchor(bh, bl):
        if anchorDistance < bl / 2.0:
            r_anchor.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((bl - anchorDistance)/dbu), snap((bh - anchorDistance)/dbu)))

    if style == "SRect":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "STriangle":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        pts_tri = [
            pya.Point(snap(baseExtent/dbu), snap((baseHeight + length)/dbu)),
            pya.Point(snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)),
            pya.Point(snap((baseExtent + width / 2.0)/dbu), snap((baseHeight + length + triangleHeight)/dbu))
        ]
        r_struct.insert(pya.Polygon(pts_tri))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "STrapezoid":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        pts_trap = [
            pya.Point(snap(baseExtent/dbu), snap(baseHeight/dbu)),
            pya.Point(snap((baseExtent + width)/dbu), snap(baseHeight/dbu)),
            pya.Point(snap((baseExtent + width / 2.0 + widthTop / 2.0)/dbu), snap((baseHeight + length)/dbu)),
            pya.Point(snap((baseExtent + width / 2.0 - widthTop / 2.0)/dbu), snap((baseHeight + length)/dbu))
        ]
        r_struct.insert(pya.Polygon(pts_trap))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "SPaddle":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        r_struct.insert(pya.Box(snap((baseExtent + width/2.0 - widthTop/2.0)/dbu), snap((baseHeight + length)/dbu), snap((baseExtent + width/2.0 + widthTop/2.0)/dbu), snap((baseHeight + length + lengthTop)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "SCurvedHalf":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width, 90.0, 180.0, 64)
        r_struct.insert(torus)
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "SCurvedFull":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width, 0.0, 180.0, 64)
        r_struct.insert(torus)
        r_struct.insert(pya.Box(snap((baseExtent + 2.0 * radius)/dbu), snap((baseHeight - length)/dbu), snap((baseExtent + 2.0 * radius + width)/dbu), snap(baseHeight/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HRect":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        if hollowW < width / 2.0:
            r_struct -= pya.Region(pya.Box(snap((baseExtent + hollowW)/dbu), snap(baseHeight/dbu), snap((baseExtent + width - hollowW)/dbu), snap((baseHeight + length - hollowW)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HTriangle":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        pts_tri = [
            pya.Point(snap(baseExtent/dbu), snap((baseHeight + length)/dbu)),
            pya.Point(snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)),
            pya.Point(snap((baseExtent + width / 2.0)/dbu), snap((baseHeight + length + triangleHeight)/dbu))
        ]
        r_struct.insert(pya.Polygon(pts_tri))
        if hollowW < width / 2.0:
            triHollow = 2.0 * triangleHeight * hollowW / width
            pts_hollow = [
                pya.Point(snap((baseExtent + hollowW)/dbu), snap(baseHeight/dbu)),
                pya.Point(snap((baseExtent + width - hollowW)/dbu), snap(baseHeight/dbu)),
                pya.Point(snap((baseExtent + width - hollowW)/dbu), snap((baseHeight + length)/dbu)),
                pya.Point(snap((baseExtent + width / 2.0)/dbu), snap((baseHeight + length + triangleHeight - triHollow)/dbu)),
                pya.Point(snap((baseExtent + hollowW)/dbu), snap((baseHeight + length)/dbu))
            ]
            r_struct -= pya.Region(pya.Polygon(pts_hollow))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HTrapezoid":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        taper = (width - widthTop) / 2.0 / length
        wall = hollowW * math.hypot(1.0, taper)  # measured along x
        
        def trapezoid(inset, top):
            return pya.Polygon([
                pya.Point(snap((baseExtent + inset)/dbu), snap(baseHeight/dbu)),
                pya.Point(snap((baseExtent + inset + taper * top)/dbu), snap((baseHeight + top)/dbu)),
                pya.Point(snap((baseExtent + width - inset - taper * top)/dbu), snap((baseHeight + top)/dbu)),
                pya.Point(snap((baseExtent + width - inset)/dbu), snap(baseHeight/dbu))
            ])
            
        r_struct.insert(trapezoid(0.0, length))
        top = length - hollowW
        if top > 0 and wall < width / 2.0 and wall + taper * top < width / 2.0:
            r_struct -= pya.Region(trapezoid(wall, top))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HPaddle":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        r_struct.insert(pya.Box(snap((baseExtent + width/2.0 - widthTop/2.0)/dbu), snap((baseHeight + length)/dbu), snap((baseExtent + width/2.0 + widthTop/2.0)/dbu), snap((baseHeight + length + lengthTop)/dbu)))
        if hollowW < width / 2.0 and hollowW < widthTop / 2.0:
            # The two holes meet in the wider part, where there is a wall around both
            meet = baseHeight + length + (hollowW if widthTop > width else -hollowW)
            hollow1 = pya.Box(snap((baseExtent + hollowW)/dbu), snap(baseHeight/dbu), snap((baseExtent + width - hollowW)/dbu), snap(meet/dbu))
            hollow2 = pya.Box(snap((baseExtent + width/2.0 - widthTop/2.0 + hollowW)/dbu), snap(meet/dbu), snap((baseExtent + width/2.0 + widthTop/2.0 - hollowW)/dbu), snap((baseHeight + length + lengthTop - hollowW)/dbu))
            r_struct -= pya.Region(hollow1).join(pya.Region(hollow2))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HCurvedHalf":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width, 90.0, 180.0, 64)
        r_struct.insert(torus)
        if hollowW < width / 2.0:
            hollow_torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width - 2.0 * hollowW, (1.5707963267948966 + hollowW / radius) * 57.29577951308232, 180.0, 64)
            r_struct -= pya.Region(hollow_torus)
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "HCurvedFull":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width, 0.0, 180.0, 64)
        r_struct.insert(torus)
        r_struct.insert(pya.Box(snap((baseExtent + 2.0 * radius)/dbu), snap((baseHeight - length)/dbu), snap((baseExtent + 2.0 * radius + width)/dbu), snap(baseHeight/dbu)))
        if hollowW < width / 2.0:
            hollow_torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight, radius, width - 2.0 * hollowW, 0.0, 180.0, 64)
            hollow_rect = pya.Box(snap((baseExtent + 2.0 * radius + hollowW)/dbu), snap((baseHeight - length + hollowW)/dbu), snap((baseExtent + 2.0 * radius + width - hollowW)/dbu), snap(baseHeight/dbu))
            r_struct -= pya.Region(hollow_torus).join(pya.Region(hollow_rect))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "PB2":
        bx = lengthTop / 2.0 - gap / 2.0
        r_struct.insert(pya.Box(0, 0, snap((baseExtent + bx)/dbu), snap(baseHeight/dbu)))
        if gap <= lengthTop - 2.0 * width:
            r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
            r_struct.insert(pya.Box(snap(baseExtent/dbu), snap((baseHeight + length - width)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
            add_pb_anchor(baseHeight, baseExtent + bx)
            
            temp_arm = pya.Region(pya.Box(0, 0, snap((baseExtent + bx)/dbu), snap(baseHeight/dbu)))
            temp_arm.insert(pya.Box(snap((bx - width)/dbu), snap(baseHeight/dbu), snap(bx/dbu), snap((baseHeight + length2)/dbu)))
            temp_arm.transform(pya.Trans(snap((baseExtent + lengthTop / 2.0 + gap / 2.0)/dbu), snap((length - length2)/dbu)))
            r_struct.insert(temp_arm)
            
            temp_anc = pya.Region()
            if anchorDistance < (baseExtent + bx) / 2.0:
                temp_anc.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseExtent + bx - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
            temp_anc.transform(pya.Trans(snap((baseExtent + lengthTop / 2.0 + gap / 2.0)/dbu), snap((length - length2)/dbu)))
            r_anchor.insert(temp_anc)
            
    elif style == "PB3":
        bx = (lengthTop - 2.0 * gap) / 2.0
        r_struct.insert(pya.Box(0, 0, snap((baseExtent + bx / 2.0)/dbu), snap(baseHeight/dbu)))
        if gap <= (lengthTop - 4.0 * width) / 2.0:
            r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
            r_struct.insert(pya.Box(snap(baseExtent/dbu), snap((baseHeight + length - width)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
            add_pb_anchor(baseHeight, baseExtent + bx / 2.0)
            
            temp_mid = pya.Region(pya.Box(0, 0, snap(bx/dbu), snap(baseHeight/dbu)))
            temp_mid.insert(pya.Box(snap((bx - width)/2.0/dbu), snap(baseHeight/dbu), snap((bx + width)/2.0/dbu), snap((baseHeight + length2)/dbu)))
            temp_mid.transform(pya.Trans(snap((baseExtent + bx / 2.0 + gap)/dbu), snap((length - length2)/dbu)))
            r_struct.insert(temp_mid)
            
            temp_mid_anc = pya.Region()
            if anchorDistance < bx / 2.0:
                temp_mid_anc.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((bx - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
            temp_mid_anc.transform(pya.Trans(snap((baseExtent + bx / 2.0 + gap)/dbu), snap((length - length2)/dbu)))
            r_anchor.insert(temp_mid_anc)
            
            temp_right = pya.Region(pya.Box(0, 0, snap((baseExtent + bx / 2.0)/dbu), snap(baseHeight/dbu)))
            temp_right.insert(pya.Box(snap((bx / 2.0 - width)/dbu), snap(baseHeight/dbu), snap((bx / 2.0)/dbu), snap((baseHeight + length3)/dbu)))
            temp_right.transform(pya.Trans(snap((baseExtent + 2.0 * gap + 1.5 * bx)/dbu), snap((length - length3)/dbu)))
            r_struct.insert(temp_right)
            
            temp_right_anc = pya.Region()
            if anchorDistance < (baseExtent + bx / 2.0) / 2.0:
                temp_right_anc.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((baseExtent + bx / 2.0 - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
            temp_right_anc.transform(pya.Trans(snap((baseExtent + 2.0 * gap + 1.5 * bx)/dbu), snap((length - length3)/dbu)))
            r_anchor.insert(temp_right_anc)
            
    elif style == "UR":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap((baseHeight + length - width)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
        r_struct.insert(pya.Box(snap((baseExtent + lengthTop - width)/dbu), snap((baseHeight + length - length2)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "UCF":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        torus1 = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight + length, radius, width, 90.0, 180.0, 64)
        r_struct.insert(torus1)
        r_struct.insert(pya.Box(snap((baseExtent + width / 2.0 + radius)/dbu), snap((baseHeight + length + radius - width / 2.0)/dbu), snap((baseExtent + width / 2.0 + radius + lengthTop)/dbu), snap((baseHeight + length + radius + width / 2.0)/dbu)))
        torus2 = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius + lengthTop, baseHeight + length, radius, width, 0.0, 90.0, 64)
        r_struct.insert(torus2)
        r_struct.insert(pya.Box(snap((baseExtent + 2.0 * radius + lengthTop)/dbu), snap((baseHeight + length - length2)/dbu), snap((baseExtent + 2.0 * radius + lengthTop + width)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "UC":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        torus = draw_torus_arc(dbu, baseExtent + width / 2.0 + radius, baseHeight + length, radius, width, 0.0, 180.0, 64)
        r_struct.insert(torus)
        r_struct.insert(pya.Box(snap((baseExtent + 2.0 * radius)/dbu), snap((baseHeight + length - length2)/dbu), snap((baseExtent + 2.0 * radius + width)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        
    elif style == "UCC":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap((baseHeight + length - width)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
        
        # Length 2 is how far the middle beam goes down from the top or, if negative, up
        LBOT = length - length2 if length2 > 0.0 else length
        LTOP = length if length2 > 0.0 else length - length2
        r_struct.insert(pya.Box(snap((baseExtent + lengthTop / 2.0 - widthTop / 2.0)/dbu), snap((baseHeight + LBOT)/dbu), snap((baseExtent + lengthTop / 2.0 + widthTop / 2.0)/dbu), snap((baseHeight + LTOP)/dbu)))
        
        temp_mid = pya.Region(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        temp_mid.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length3)/dbu)))
        temp_mid.transform(pya.Trans(snap((lengthTop - width)/dbu), snap((length - length3)/dbu)))
        r_struct.insert(temp_mid)
        
        temp_mid_anc = pya.Region()
        if anchorDistance < baseExtent + width / 2.0:
            temp_mid_anc.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((2.0 * baseExtent + width - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
        temp_mid_anc.transform(pya.Trans(snap((lengthTop - width)/dbu), snap((length - length3)/dbu)))
        r_anchor.insert(temp_mid_anc)
        
    elif style == "UCP":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length)/dbu)))
        add_s_anchor(width, baseHeight, baseExtent)
        r_struct.insert(pya.Box(snap(baseExtent/dbu), snap((baseHeight + length - width)/dbu), snap((baseExtent + lengthTop)/dbu), snap((baseHeight + length)/dbu)))
        
        r_struct.insert(pya.Box(snap((baseExtent + lengthTop / 2.0 - widthTop / 2.0)/dbu), snap((baseHeight + length - width / 2.0 - length2)/dbu), snap((baseExtent + lengthTop / 2.0 + widthTop / 2.0)/dbu), snap((baseHeight + length - width / 2.0 + (length2_up if length2_up > 0.0 else length2))/dbu)))
        
        temp_mid = pya.Region(pya.Box(0, 0, snap((2.0 * baseExtent + width)/dbu), snap(baseHeight/dbu)))
        temp_mid.insert(pya.Box(snap(baseExtent/dbu), snap(baseHeight/dbu), snap((baseExtent + width)/dbu), snap((baseHeight + length3)/dbu)))
        temp_mid.transform(pya.Trans(snap((lengthTop - width)/dbu), snap((length - length3)/dbu)))
        r_struct.insert(temp_mid)
        
        temp_mid_anc = pya.Region()
        if anchorDistance < baseExtent + width / 2.0:
            temp_mid_anc.insert(pya.Box(snap(anchorDistance/dbu), snap(anchorDistance/dbu), snap((2.0 * baseExtent + width - anchorDistance)/dbu), snap((baseHeight - anchorDistance)/dbu)))
        temp_mid_anc.transform(pya.Trans(snap((lengthTop - width)/dbu), snap((length - length3)/dbu)))
        r_anchor.insert(temp_mid_anc)
        
    elif style == "CE":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width + 2.0 * rX1)/dbu), snap((baseHeight + rY1)/dbu)))
        ellipse1 = draw_ellipse(dbu, baseExtent, baseHeight + rY1, rX1, rY1, 64)
        r_struct -= pya.Region(ellipse1)
        r_struct -= pya.Box(0, snap(baseHeight/dbu), snap(baseExtent/dbu), snap((baseHeight + rY1)/dbu))
        
        ellipse2 = draw_ellipse(dbu, baseExtent + width + 2.0 * rX1, baseHeight + rY1, rX1, rY1, 64)
        r_struct -= pya.Region(ellipse2)
        r_struct -= pya.Box(snap((baseExtent + width + 2.0 * rX1)/dbu), snap(baseHeight/dbu), snap((2.0 * baseExtent + width + 2.0 * rX1)/dbu), snap((baseHeight + rY1)/dbu))
        
        r_struct.insert(pya.Box(snap((baseExtent + rX1)/dbu), snap((baseHeight + rY1)/dbu), snap((baseExtent + rX1 + width)/dbu), snap((baseHeight + rY1 + length)/dbu)))
        add_s_anchor(width + 2.0 * rX1, baseHeight, baseExtent)
        
    elif style == "CEPaddle":
        r_struct.insert(pya.Box(0, 0, snap((2.0 * baseExtent + width + 2.0 * rX1)/dbu), snap((baseHeight + rY1)/dbu)))
        ellipse1 = draw_ellipse(dbu, baseExtent, baseHeight + rY1, rX1, rY1, 64)
        r_struct -= pya.Region(ellipse1)
        r_struct -= pya.Box(0, snap(baseHeight/dbu), snap(baseExtent/dbu), snap((baseHeight + rY1)/dbu))
        
        ellipse2 = draw_ellipse(dbu, baseExtent + width + 2.0 * rX1, baseHeight + rY1, rX1, rY1, 64)
        r_struct -= pya.Region(ellipse2)
        r_struct -= pya.Box(snap((baseExtent + width + 2.0 * rX1)/dbu), snap(baseHeight/dbu), snap((2.0 * baseExtent + width + 2.0 * rX1)/dbu), snap((baseHeight + rY1)/dbu))
        
        r_struct.insert(pya.Box(snap((baseExtent + rX1)/dbu), snap((baseHeight + rY1)/dbu), snap((baseExtent + rX1 + width)/dbu), snap((baseHeight + rY1 + length)/dbu)))
        r_struct.insert(pya.Box(snap((baseExtent + rX1 - rX2)/dbu), snap((baseHeight + rY1 + length)/dbu), snap((baseExtent + rX1 + width + rX2)/dbu), snap((baseHeight + rY1 + length + rY2)/dbu)))
        
        ellipse3 = draw_ellipse(dbu, baseExtent + rX1 - rX2, baseHeight + rY1 + length, rX2, rY2, 64)
        r_struct -= pya.Region(ellipse3)
        ellipse4 = draw_ellipse(dbu, baseExtent + rX1 + width + rX2, baseHeight + rY1 + length, rX2, rY2, 64)
        r_struct -= pya.Region(ellipse4)
        
        r_struct.insert(pya.Box(snap((baseExtent + rX1 - rX2 - paddleW)/dbu), snap((baseHeight + rY1 + length + rY2)/dbu), snap((baseExtent + rX1 + width + rX2 + paddleW)/dbu), snap((baseHeight + rY1 + length + rY2 + paddleL)/dbu)))
        add_s_anchor(width + 2.0 * rX1, baseHeight, baseExtent)
        
    r_struct.merge()
    r_anchor.merge()
    return r_struct, r_anchor


def draw_cantilever_array_generic(layout, style, width, startL, endL, pitch, numElements, baseHeight, baseExtent, variance):
    dbu = layout.dbu
    r_struct = pya.Region()
    
    baseLength = 2.0 * baseExtent + (numElements - 1) * pitch + width
    r_struct.insert(pya.Box(0, 0, snap(baseLength/dbu), snap(baseHeight/dbu)))
    
    curr_l = startL
    if style == "Linear":
        for i in range(numElements):
            x = baseExtent + i * pitch
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap((baseHeight + curr_l)/dbu)))
            curr_l += variance
    elif style == "Custom":
        shortest, longest = sorted((startL, endL))
        step = math.copysign(variance, endL - startL)  # always towards End Length
        for i in range(numElements):
            x = baseExtent + i * pitch
            top = baseHeight + min(max(startL + i * step, shortest), longest)
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap(top/dbu)))
    elif style == "Percentage":
        for i in range(numElements):
            x = baseExtent + i * pitch
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap((baseHeight + curr_l)/dbu)))
            curr_l *= (1.0 + variance / 100.0)
    elif style == "Sinusoid":
        sinInc = 2.0 * math.pi / numElements
        for i in range(numElements):
            x = baseExtent + i * pitch
            sineLength = startL + variance * math.sin(i * sinInc)
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap((baseHeight + sineLength)/dbu)))
    elif style == "LinearSE":
        deltaL = (endL - startL) / float(numElements - 1) if numElements > 1 else 0.0
        for i in range(numElements):
            x = baseExtent + i * pitch
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap((baseHeight + curr_l)/dbu)))
            curr_l += deltaL
    elif style == "NonLinearSE":
        ratio = abs(endL / startL) if startL != 0.0 else endL
        root = 1.0 / float(numElements - 1) if numElements > 1 else 1.0
        for i in range(numElements):
            x = baseExtent + i * pitch
            r_struct.insert(pya.Box(snap(x/dbu), snap(baseHeight/dbu), snap((x + width)/dbu), snap((baseHeight + curr_l)/dbu)))
            if startL != 0.0:
                curr_l *= ratio ** root
            else:
                curr_l = 1.0 * (ratio ** root)
                
    r_struct.merge()
    return r_struct


# 31. Draw Archimedean Spiral
def draw_spiral_arch(layout, width, turns, separation, inc):
    dbu = layout.dbu
    upper_lim = math.pi * 2.0 * turns
    a = (separation + width) / (math.pi * 2.0)
    
    pts = []
    theta = 0.0
    while theta <= upper_lim + 1e-9:
        r = a * theta
        x = r * math.cos(theta)
        y = r * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta += inc
        
    theta = upper_lim
    while theta >= -1e-9:
        r = a * theta
        x = (r + width) * math.cos(theta)
        y = (r + width) * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta -= inc
        
    pts_dbu = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts]
    region = pya.Region()
    region.insert(pya.Polygon(pts_dbu))
    region.merge()
    return region


# 32. Draw Fermat Spiral
def draw_spiral_fermat(layout, width, turns, a, inc):
    dbu = layout.dbu
    upper_lim = math.pi * 2.0 * turns
    
    pts = []
    theta = 0.0
    while theta <= upper_lim + 1e-9:
        r = math.sqrt(a * a * theta)
        x = r * math.cos(theta)
        y = r * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta += inc
        
    theta = upper_lim
    while theta >= -1e-9:
        r = math.sqrt(a * a * theta)
        x = (r + width) * math.cos(theta)
        y = (r + width) * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta -= inc
        
    pts_dbu = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts]
    region = pya.Region()
    region.insert(pya.Polygon(pts_dbu))
    region.merge()
    return region


# 33. Draw Logarithmic Spiral
def draw_spiral_log(layout, width, turns, a, b, inc):
    dbu = layout.dbu
    upper_lim = math.pi * 2.0 * turns
    
    pts = []
    theta = 0.0
    while theta <= upper_lim + 1e-9:
        r = a * math.exp(b * theta)
        x = r * math.cos(theta)
        y = r * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta += inc
        
    theta = upper_lim
    while theta >= -1e-9:
        r = a * math.exp(b * theta)
        x = (r + width) * math.cos(theta)
        y = (r + width) * math.sin(theta)
        pts.append(pya.DPoint(x, y))
        theta -= inc
        
    pts_dbu = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts]
    region = pya.Region()
    region.insert(pya.Polygon(pts_dbu))
    region.merge()
    return region

# --- NEW HELPERS FOR EXTENDED PCells ---

def rotate_and_translate_dpoints(dpoints, theta, x_trans, y_trans):
    rad = math.radians(theta)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)
    res = []
    for p in dpoints:
        px = p.x if hasattr(p, "x") else p[0]
        py = p.y if hasattr(p, "y") else p[1]
        rx = px * cos_t - py * sin_t
        ry = px * sin_t + py * cos_t
        res.append(pya.DPoint(rx + x_trans, ry + y_trans))
    return res

def transform_dpoly(dpoly, theta, x_trans, y_trans, dbu):
    pts = [p for p in dpoly.each_point_hull()]
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def make_transformed_box(dbu, cx, cy, w, h, theta, x_trans, y_trans):
    x1, y1 = cx - w/2.0, cy - h/2.0
    x2, y2 = cx + w/2.0, cy + h/2.0
    pts = [pya.DPoint(x1, y1), pya.DPoint(x2, y1), pya.DPoint(x2, y2), pya.DPoint(x1, y2)]
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_circle_dpoly(cx, cy, r, num_sides):
    pts = []
    da = 2.0 * math.pi / num_sides
    for i in range(num_sides):
        a = i * da
        pts.append(pya.DPoint(cx + r * math.cos(a), cy + r * math.sin(a)))
    return pya.DPolygon(pts)

def draw_circle_three(layout, x1, y1, x2, y2, x3, y3, num_sides):
    dbu = layout.dbu
    offset = x2**2 + y2**2
    p1x_sq = x1**2 + y1**2
    p3x_sq = x3**2 + y3**2
    bc = (p1x_sq - offset) / 2.0
    cd = (offset - p3x_sq) / 2.0
    det = (x1 - x2) * (y2 - y3) - (x2 - x3) * (y1 - y2)
    if abs(det) < 1e-7:
        pts = [pya.Point(snap(x1/dbu), snap(y1/dbu)), pya.Point(snap(x3/dbu), snap(y3/dbu))]
        return pya.Path(pts, 1).simple_polygon()
    centerx = (bc * (y2 - y3) - cd * (y1 - y2)) / det
    centery = (cd * (x1 - x2) - bc * (x2 - x3)) / det
    radius = math.sqrt((x2 - centerx)**2 + (y2 - centery)**2)
    
    pts = []
    da = 2.0 * math.pi / num_sides
    for i in range(num_sides):
        a = i * da
        pts.append(pya.Point(snap((centerx + radius * math.cos(a))/dbu), snap((centery + radius * math.sin(a))/dbu)))
    return pya.Polygon(pts)

def draw_circle_wave(layout, radius, n, amp_sin, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    pts = []
    da = 2.0 * math.pi / num_sides
    for i in range(num_sides):
        a = i * da
        r_pert = radius + amp_sin * math.sin(a * n)
        pts.append(pya.DPoint(r_pert * math.cos(a), r_pert * math.sin(a)))
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_cross(layout, width, length, theta, x_trans, y_trans):
    dbu = layout.dbu
    hW = width / 2.0
    hL = length
    pts = [
        pya.DPoint(-hW, -hW),
        pya.DPoint(-hW, -hL),
        pya.DPoint(hW, -hL),
        pya.DPoint(hW, -hW),
        pya.DPoint(hL, -hW),
        pya.DPoint(hL, hW),
        pya.DPoint(hW, hW),
        pya.DPoint(hW, hL),
        pya.DPoint(-hW, hL),
        pya.DPoint(-hW, hW),
        pya.DPoint(-hL, hW),
        pya.DPoint(-hL, -hW)
    ]
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_rectangular_su_shape(layout, L1, L2, L3, W, theta, x_trans, y_trans):
    dbu = layout.dbu
    dpoints = [
        pya.DPoint(0.0, 0.0),
        pya.DPoint(0.0, L1),
        pya.DPoint(L2, L1),
        pya.DPoint(L2, L1 + L3)
    ]
    pts_trans = rotate_and_translate_dpoints(dpoints, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    path = pya.Path(pts_itype, snap(W/dbu))
    return path.simple_polygon()

def draw_rectangular_taper(layout, w1, L1, w2, L2, theta, x_trans, y_trans):
    dbu = layout.dbu
    pts = [
        pya.DPoint(0.0, -w1/2.0),
        pya.DPoint(L1, -w1/2.0),
        pya.DPoint(L1 + L2, -w2/2.0),
        pya.DPoint(L1 + L2, w2/2.0),
        pya.DPoint(L1, w1/2.0),
        pya.DPoint(0.0, w1/2.0)
    ]
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_torus_w(layout, r, w, angle_start, angle_stop, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    rin = r - w / 2.0
    rout = r + w / 2.0
    angle_diff = angle_stop - angle_start
    if angle_diff < 0:
        angle_diff += 360.0
    da = angle_diff / num_sides
    pts = []
    for i in range(num_sides + 1):
        a = math.radians(angle_start + i * da)
        pts.append(pya.DPoint(rin * math.cos(a), rin * math.sin(a)))
    for i in range(num_sides, -1, -1):
        a = math.radians(angle_start + i * da)
        pts.append(pya.DPoint(rout * math.cos(a), rout * math.sin(a)))
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_torus_wave_in(layout, rad_in, rad_out, n, amp, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    pts = []
    c = 2.0 * math.pi / num_sides
    for i in range(num_sides + 1):
        angle = i * c
        r = rad_in + amp * math.sin(angle * n)
        pts.append(pya.DPoint(r * math.cos(angle), r * math.sin(angle)))
    for i in range(num_sides, -1, -1):
        angle = i * c
        r = rad_out + amp * math.sin(angle * n)
        pts.append(pya.DPoint(r * math.cos(angle), r * math.sin(angle)))
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_torus_wave_out(layout, rad_in, rad_out, n, amp, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    pts = []
    c = 2.0 * math.pi / num_sides
    for i in range(num_sides + 1):
        angle = i * c
        r = rad_in + amp * math.sin(angle * n)
        pts.append(pya.DPoint(r * math.cos(angle), r * math.sin(angle)))
    for i in range(num_sides, -1, -1):
        angle = i * c
        r = rad_out + amp * math.cos(angle * n)
        pts.append(pya.DPoint(r * math.cos(angle), r * math.sin(angle)))
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    return pya.Polygon(pts_itype)

def draw_t_junction(layout, w1, w2, L1, L2, rad, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    y_top = 2.0 * rad + L1
    
    poly_vert = pya.DPolygon(pya.DBox(-w1/2.0, 0.0, w1/2.0, y_top))
    poly_horiz = pya.DPolygon(pya.DBox(w1/2.0, rad + L1/2.0 - w2/2.0, w1/2.0 + L2 + rad, rad + L1/2.0 + w2/2.0))
    
    dpolys = [poly_vert, poly_horiz]
    if rad > 0.0:
        dpolys.append(draw_circle_dpoly(0.0, 0.0, rad, num_sides))
        dpolys.append(draw_circle_dpoly(0.0, y_top, rad, num_sides))
        dpolys.append(draw_circle_dpoly(w1/2.0 + L2 + rad, rad + L1/2.0, rad, num_sides))
        
    region = pya.Region()
    for dp in dpolys:
        region.insert(transform_dpoly(dp, theta, x_trans, y_trans, dbu))
    region.merge()
    return region

def draw_h_junction(layout, w1, w2, L1, L2, rad, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    y_top = 2.0 * rad + L1
    
    poly_vert1 = pya.DPolygon(pya.DBox(-w1/2.0, 0.0, w1/2.0, y_top))
    poly_vert2 = pya.DPolygon(pya.DBox(w1/2.0 + L2, 0.0, 3.0*w1/2.0 + L2, y_top))
    poly_horiz = pya.DPolygon(pya.DBox(w1/2.0, rad + L1/2.0 - w2/2.0, w1/2.0 + L2, rad + L1/2.0 + w2/2.0))
    
    dpolys = [poly_vert1, poly_vert2, poly_horiz]
    if rad > 0.0:
        dpolys.append(draw_circle_dpoly(0.0, 0.0, rad, num_sides))
        dpolys.append(draw_circle_dpoly(0.0, y_top, rad, num_sides))
        dpolys.append(draw_circle_dpoly(w1 + L2, 0.0, rad, num_sides))
        dpolys.append(draw_circle_dpoly(w1 + L2, y_top, rad, num_sides))
        
    region = pya.Region()
    for dp in dpolys:
        region.insert(transform_dpoly(dp, theta, x_trans, y_trans, dbu))
    region.merge()
    return region

def draw_arrow_junction(layout, w1, w2, L1, L2, rad, num_sides, junction_angle, theta, x_trans, y_trans):
    dbu = layout.dbu
    rad_ja = math.radians(junction_angle)
    x = (rad + L1) * math.cos(rad_ja)
    y = (rad + L1) * math.sin(rad_ja)
    
    branch_pts = [pya.DPoint(0.0, 0.0), pya.DPoint(-x, y), pya.DPoint(0.0, 2.0 * y)]
    branch_trans = rotate_and_translate_dpoints(branch_pts, theta, x_trans, y_trans)
    branch_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in branch_trans]
    branch_path = pya.Path(branch_itype, snap(w1/dbu))
    
    stem_pts = [pya.DPoint(-x, y), pya.DPoint(-x + rad + L2, y)]
    stem_trans = rotate_and_translate_dpoints(stem_pts, theta, x_trans, y_trans)
    stem_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in stem_trans]
    stem_path = pya.Path(stem_itype, snap(w2/dbu))
    
    region = pya.Region()
    region.insert(branch_path.simple_polygon())
    region.insert(stem_path.simple_polygon())
    
    if rad > 0.0:
        c1 = draw_circle_dpoly(0.0, 0.0, rad, num_sides)
        c2 = draw_circle_dpoly(0.0, 2.0 * y, rad, num_sides)
        c3 = draw_circle_dpoly(-x + rad + L2, y, rad, num_sides)
        region.insert(transform_dpoly(c1, theta, x_trans, y_trans, dbu))
        region.insert(transform_dpoly(c2, theta, x_trans, y_trans, dbu))
        region.insert(transform_dpoly(c3, theta, x_trans, y_trans, dbu))
        
    region.merge()
    return region

def draw_meander_channel(layout, L1, H1, L2, H2, width, amplitude, num_periods, num_curve_segments, a, b, c, theta, x_trans, y_trans, style):
    dbu = layout.dbu
    startX = L1 / 2.0
    pts = [pya.DPoint(startX, 0.0), pya.DPoint(startX + a, 0.0)]
    
    x_meander_start = startX + a
    if style == 0:
        n = num_periods / b
        da = b / num_curve_segments
        for i in range(num_curve_segments + 1):
            dx = i * da
            dy = amplitude * math.sin(2.0 * math.pi * n * dx)
            pts.append(pya.DPoint(x_meander_start + dx, dy))
    elif style == 1:
        delta = b / (num_periods * 2)
        curr_x = delta
        while curr_x <= b:
            pts.append(pya.DPoint(curr_x + x_meander_start, amplitude))
            pts.append(pya.DPoint(curr_x + x_meander_start, -amplitude))
            curr_x += delta
            pts.append(pya.DPoint(curr_x + x_meander_start, 0.0))
            curr_x += delta
    elif style == 2:
        delta = b / (num_periods * 3)
        curr_x = delta
        while curr_x <= b:
            pts.append(pya.DPoint(curr_x + x_meander_start, amplitude))
            pts.append(pya.DPoint(curr_x + delta + x_meander_start, -amplitude))
            pts.append(pya.DPoint(curr_x + 2.0 * delta + x_meander_start, 0.0))
            curr_x += 3.0 * delta
    elif style == 3:
        delta = b / (num_periods * 2)
        curr_x = 0.0
        while curr_x < b - 1e-9:
            pts.append(pya.DPoint(curr_x + x_meander_start, amplitude))
            pts.append(pya.DPoint(curr_x + delta + x_meander_start, amplitude))
            pts.append(pya.DPoint(curr_x + delta + x_meander_start, -amplitude))
            pts.append(pya.DPoint(curr_x + 2.0 * delta + x_meander_start, -amplitude))
            pts.append(pya.DPoint(curr_x + 2.0 * delta + x_meander_start, 0.0))
            curr_x += 2.0 * delta
            
    pts.append(pya.DPoint(startX + a + b + c, 0.0))
    pts = clean_duplicate_points(pts)
    
    pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
    pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
    channel_path = pya.Path(pts_itype, snap(width/dbu))
    
    region = pya.Region()
    region.insert(channel_path.simple_polygon())
    
    if L1 > 0.0 and H1 > 0.0:
        region.insert(make_transformed_box(dbu, 0.0, 0.0, L1, H1, theta, x_trans, y_trans))
        
    if L2 > 0.0 and H2 > 0.0:
        cx_r2 = startX + a + b + c + L2 / 2.0
        region.insert(make_transformed_box(dbu, cx_r2, 0.0, L2, H2, theta, x_trans, y_trans))
        
    region.merge()
    return region

def clean_duplicate_points(pts):
    cleaned = []
    for p in pts:
        if not cleaned or (abs(p.x - cleaned[-1].x) > 1e-9 or abs(p.y - cleaned[-1].y) > 1e-9):
            cleaned.append(p)
    return cleaned

def draw_directional_coupler_1(layout, L1, w1, we1, L2, L3, w2, we2, g, r, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    y_mid = -w1/2.0 - g - w2/2.0
    
    top_clad = pya.DPolygon(pya.DBox(-L1/2.0, -(w1/2.0 + we1), L1/2.0, w1/2.0 + we1))
    bot_clad_rect = pya.DPolygon(pya.DBox(-L2/2.0, y_mid - (w2/2.0 + we2), L2/2.0, y_mid + w2/2.0 + we2))
    torus_clad_r = draw_torus_w_dpoly(L2/2.0, y_mid - r, r, w2 + 2.0*we2, 0.0, 90.0, num_sides)
    torus_clad_l = mirror_dpoly_x(torus_clad_r)
    
    x_end_l = L2/2.0 + r - w2/2.0 - we2
    x_end_r = L2/2.0 + r + w2/2.0 + we2
    end_rect_r = pya.DPolygon(pya.DBox(x_end_l, y_mid - r - L3, x_end_r, y_mid - r))
    end_rect_l = mirror_dpoly_x(end_rect_r)
    
    clad_reg = pya.Region()
    clad_reg.insert(pya.Polygon.from_dpoly(top_clad * (1.0/dbu)))
    clad_reg.insert(pya.Polygon.from_dpoly(bot_clad_rect * (1.0/dbu)))
    clad_reg.insert(pya.Polygon.from_dpoly(torus_clad_r * (1.0/dbu)))
    clad_reg.insert(pya.Polygon.from_dpoly(torus_clad_l * (1.0/dbu)))
    clad_reg.insert(pya.Polygon.from_dpoly(end_rect_r * (1.0/dbu)))
    clad_reg.insert(pya.Polygon.from_dpoly(end_rect_l * (1.0/dbu)))
    clad_reg.merge()
    
    top_core = pya.DPolygon(pya.DBox(-L1/2.0, -w1/2.0, L1/2.0, w1/2.0))
    bot_core_rect = pya.DPolygon(pya.DBox(-L2/2.0, y_mid - w2/2.0, L2/2.0, y_mid + w2/2.0))
    torus_core_r = draw_torus_w_dpoly(L2/2.0, y_mid - r, r, w2, 0.0, 91.0, num_sides)
    torus_core_l = mirror_dpoly_x(torus_core_r)
    
    x_c_l = L2/2.0 + r - w2/2.0
    x_c_r = L2/2.0 + r + w2/2.0
    end_core_r = pya.DPolygon(pya.DBox(x_c_l, y_mid - r - L3, x_c_r, y_mid - r))
    end_core_l = mirror_dpoly_x(end_core_r)
    
    core_reg = pya.Region()
    core_reg.insert(pya.Polygon.from_dpoly(top_core * (1.0/dbu)))
    core_reg.insert(pya.Polygon.from_dpoly(bot_core_rect * (1.0/dbu)))
    core_reg.insert(pya.Polygon.from_dpoly(torus_core_r * (1.0/dbu)))
    core_reg.insert(pya.Polygon.from_dpoly(torus_core_l * (1.0/dbu)))
    core_reg.insert(pya.Polygon.from_dpoly(end_core_r * (1.0/dbu)))
    core_reg.insert(pya.Polygon.from_dpoly(end_core_l * (1.0/dbu)))
    core_reg.merge()
    
    clad_reg -= core_reg
    
    final_region = pya.Region()
    for poly in clad_reg.each():
        pts = [pya.DPoint(p.x * dbu, p.y * dbu) for p in poly.each_point_hull()]
        pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
        pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
        final_region.insert(pya.Polygon(pts_itype))
        
    final_region.merge()
    return final_region

def draw_directional_coupler_2(layout, L1, w1, we1, L2, L3, w2, we2, g, r, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    y_mid = -w1/2.0 - g - w2/2.0
    
    bot_clad_rect = pya.DPolygon(pya.DBox(-L2/2.0, y_mid - (w2/2.0 + we2), L2/2.0, y_mid + w2/2.0 + we2))
    torus_clad_r = draw_torus_w_dpoly(L2/2.0, y_mid - r, r, w2 + 2.0*we2, 0.0, 90.0, num_sides)
    torus_clad_l = mirror_dpoly_x(torus_clad_r)
    x_end_l = L2/2.0 + r - w2/2.0 - we2
    x_end_r = L2/2.0 + r + w2/2.0 + we2
    end_rect_r = pya.DPolygon(pya.DBox(x_end_l, y_mid - r - L3, x_end_r, y_mid - r))
    end_rect_l = mirror_dpoly_x(end_rect_r)
    
    lower_clad = pya.Region()
    lower_clad.insert(pya.Polygon.from_dpoly(bot_clad_rect * (1.0/dbu)))
    lower_clad.insert(pya.Polygon.from_dpoly(torus_clad_r * (1.0/dbu)))
    lower_clad.insert(pya.Polygon.from_dpoly(torus_clad_l * (1.0/dbu)))
    lower_clad.insert(pya.Polygon.from_dpoly(end_rect_r * (1.0/dbu)))
    lower_clad.insert(pya.Polygon.from_dpoly(end_rect_l * (1.0/dbu)))
    lower_clad.merge()
    
    bot_core_rect = pya.DPolygon(pya.DBox(-L2/2.0, y_mid - w2/2.0, L2/2.0, y_mid + w2/2.0))
    torus_core_r = draw_torus_w_dpoly(L2/2.0, y_mid - r, r, w2, 0.0, 91.0, num_sides)
    torus_core_l = mirror_dpoly_x(torus_core_r)
    x_c_l = L2/2.0 + r - w2/2.0
    x_c_r = L2/2.0 + r + w2/2.0
    end_core_r = pya.DPolygon(pya.DBox(x_c_l, y_mid - r - L3, x_c_r, y_mid - r))
    end_core_l = mirror_dpoly_x(end_core_r)
    
    lower_core = pya.Region()
    lower_core.insert(pya.Polygon.from_dpoly(bot_core_rect * (1.0/dbu)))
    lower_core.insert(pya.Polygon.from_dpoly(torus_core_r * (1.0/dbu)))
    lower_core.insert(pya.Polygon.from_dpoly(torus_core_l * (1.0/dbu)))
    lower_core.insert(pya.Polygon.from_dpoly(end_core_r * (1.0/dbu)))
    lower_core.insert(pya.Polygon.from_dpoly(end_core_l * (1.0/dbu)))
    lower_core.merge()
    
    upper_clad = lower_clad.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    upper_core = lower_core.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    
    clad_reg = pya.Region()
    clad_reg.insert(pya.Polygon.from_dpoly(pya.DPolygon(pya.DBox(-L1/2.0, -(w1/2.0 + we1), L1/2.0, w1/2.0 + we1)) * (1.0/dbu)))
    clad_reg.insert(lower_clad)
    clad_reg.insert(upper_clad)
    clad_reg.merge()
    
    core_reg = pya.Region()
    core_reg.insert(pya.Polygon.from_dpoly(pya.DPolygon(pya.DBox(-L1/2.0, -w1/2.0, L1/2.0, w1/2.0)) * (1.0/dbu)))
    core_reg.insert(lower_core)
    core_reg.insert(upper_core)
    core_reg.merge()
    
    clad_reg -= core_reg
    
    final_region = pya.Region()
    for poly in clad_reg.each():
        pts = [pya.DPoint(p.x * dbu, p.y * dbu) for p in poly.each_point_hull()]
        pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
        pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
        final_region.insert(pya.Polygon(pts_itype))
        
    final_region.merge()
    return final_region

def draw_torus_w_dpoly(cx, cy, r, w, angle_start, angle_stop, num_sides):
    rin = r - w / 2.0
    rout = r + w / 2.0
    angle_diff = angle_stop - angle_start
    if angle_diff < 0:
        angle_diff += 360.0
    da = angle_diff / num_sides
    pts = []
    for i in range(num_sides + 1):
        a = math.radians(angle_start + i * da)
        pts.append(pya.DPoint(cx + rin * math.cos(a), cy + rin * math.sin(a)))
    for i in range(num_sides, -1, -1):
        a = math.radians(angle_start + i * da)
        pts.append(pya.DPoint(cx + rout * math.cos(a), cy + rout * math.sin(a)))
    return pya.DPolygon(pts)

def mirror_dpoly_x(dpoly):
    pts = [pya.DPoint(-p.x, p.y) for p in dpoly.each_point_hull()]
    return pya.DPolygon(pts)

def draw_directional_coupler_ushape(dbu, w, g, L1, L2, r, num_sides):
    uShape = pya.Region()
    uShape.insert(pya.Polygon.from_dpoly(pya.DPolygon(pya.DBox(0.0, -w/2.0, L1/2.0, w/2.0)) * (1.0/dbu)))
    
    torus = draw_torus_w_dpoly(L1/2.0, -r, r, w, 0.0, 90.0, num_sides)
    uShape.insert(pya.Polygon.from_dpoly(torus * (1.0/dbu)))
    
    uShape.insert(pya.Polygon.from_dpoly(pya.DPolygon(pya.DBox(L1/2.0 + r - w/2.0, -r - L2, L1/2.0 + r + w/2.0, -r)) * (1.0/dbu)))
    uShape.merge()
    
    mirrored = uShape.dup().transform(pya.Trans(pya.Trans.M90, 0, 0))
    uShape.insert(mirrored)
    uShape.merge()
    return uShape

def draw_directional_coupler_3(layout, w, wE, g, L1, L2, r, num_sides, theta, x_trans, y_trans):
    dbu = layout.dbu
    clad_local = draw_directional_coupler_ushape(dbu, w + 2.0*wE, g, L1, L2, r, num_sides)
    top_clad = clad_local.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    top_clad.transform(pya.Trans(0, snap((g + w)/dbu)))
    
    clad_reg = pya.Region()
    clad_reg.insert(clad_local)
    clad_reg.insert(top_clad)
    clad_reg.merge()
    
    core_local = draw_directional_coupler_ushape(dbu, w, g, L1, L2, r, num_sides)
    top_core = core_local.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    top_core.transform(pya.Trans(0, snap((g + w)/dbu)))
    
    core_reg = pya.Region()
    core_reg.insert(core_local)
    core_reg.insert(top_core)
    core_reg.merge()
    
    clad_reg -= core_reg
    clad_reg.transform(pya.Trans(0, snap((-w/2.0 - g/2.0)/dbu)))
    
    final_region = pya.Region()
    for poly in clad_reg.each():
        pts = [pya.DPoint(p.x * dbu, p.y * dbu) for p in poly.each_point_hull()]
        pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
        pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
        final_region.insert(pya.Polygon(pts_itype))
        
    final_region.merge()
    return final_region

def sbend_edges(x1, y1, x2, y2, w, n_pts):
    """Edges of a Bezier S-bend of width w, horizontal at both ends: two lists of points.

    The outline is offset along the exact normals of the curve. A pya.Path would cut
    its ends perpendicular to the first and last chords, which are slightly tilted, and
    leave a wedge at the joint with a straight waveguide.
    """
    xm = (x1 + x2)/2.0
    left = []
    right = []
    for i, (x, y) in enumerate(compute_bezier_pts(x1, y1, xm, y1, xm, y2, x2, y2, n_pts)):
        t = i / float(n_pts)
        u = 1.0 - t
        # Tangent: derivative of the Bezier curve
        tx = 1.5 * (x2 - x1) * (u**2 + t**2)
        ty = 6.0 * (y2 - y1) * u * t
        norm = math.hypot(tx, ty)
        nx, ny = (-ty/norm, tx/norm) if norm > 0 else (0.0, 1.0)
        left.append((x + nx * w/2.0, y + ny * w/2.0))
        right.append((x - nx * w/2.0, y - ny * w/2.0))
    return left, right

def draw_sbend(dbu, x1, y1, x2, y2, w, n_pts=128):
    left, right = sbend_edges(x1, y1, x2, y2, w, n_pts)
    return pya.Region(pya.Polygon([pya.Point(snap(x/dbu), snap(y/dbu)) for x, y in left + right[::-1]])).merged()

def draw_directional_coupler_sbend(dbu, w, g, L1, LB, HB, shape_reso):
    """Straight half waveguide (L1/2) followed by a Bezier S-bend, mirrored at x = 0."""
    n_pts = int(shape_reso) if shape_reso > 8 else 32
    upper, lower = sbend_edges(L1/2.0, 0.0, L1/2.0 + LB, -HB, w, n_pts)
    pts = [(0.0, w/2.0)] + upper + lower[::-1] + [(0.0, -w/2.0)]
    sShape = pya.Region(pya.Polygon([pya.Point(snap(x/dbu), snap(y/dbu)) for x, y in pts]))
    sShape.merge()
    
    mirrored = sShape.dup().transform(pya.Trans(pya.Trans.M90, 0, 0))
    sShape.insert(mirrored)
    sShape.merge()
    return sShape

def draw_directional_coupler_4(layout, w, wE, g, L1, LB, HB, theta, x_trans, y_trans):
    dbu = layout.dbu
    shape_reso = 64.0
    
    clad_local = draw_directional_coupler_sbend(dbu, w + 2.0*wE, g, L1, LB, HB, shape_reso)
    top_clad = clad_local.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    top_clad.transform(pya.Trans(0, snap((g + w)/dbu)))
    
    clad_reg = pya.Region()
    clad_reg.insert(clad_local)
    clad_reg.insert(top_clad)
    clad_reg.merge()
    
    core_local = draw_directional_coupler_sbend(dbu, w, g, L1, LB, HB, shape_reso)
    top_core = core_local.dup().transform(pya.Trans(pya.Trans.R180, 0, 0))
    top_core.transform(pya.Trans(0, snap((g + w)/dbu)))
    
    core_reg = pya.Region()
    core_reg.insert(core_local)
    core_reg.insert(top_core)
    core_reg.merge()
    
    clad_reg -= core_reg
    clad_reg.transform(pya.Trans(0, snap((-w/2.0 - g/2.0)/dbu)))
    
    final_region = pya.Region()
    for poly in clad_reg.each():
        pts = [pya.DPoint(p.x * dbu, p.y * dbu) for p in poly.each_point_hull()]
        pts_trans = rotate_and_translate_dpoints(pts, theta, x_trans, y_trans)
        pts_itype = [pya.Point(snap(p.x/dbu), snap(p.y/dbu)) for p in pts_trans]
        final_region.insert(pya.Polygon(pts_itype))
        
    final_region.merge()
    return final_region




