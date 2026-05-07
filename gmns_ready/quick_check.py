"""
Quick Check for GMNS Network Files
Read-only structural validator following the GMNS validation prompt index
(Levels 1-7, with sub-section codes such as 1D, 2B, 6B). No input files
are modified.

For automatic fixes, copy the prompt at:
  https://github.com/hhhhhenanZ/gmns_ready/wiki/GMNS-Network-Validator-Prompt
and use it on a GenAI platform together with your input files.

@author: hnzhu
"""

import os
import sys
import pandas as pd
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')


PROMPT_URL = "https://github.com/hhhhhenanZ/gmns_ready/wiki/GMNS-Network-Validator-Prompt"


class QuickChecker:
    """Read-only structural check of GMNS input files (Levels 1-7)."""

    STAGE2_FILES = ['origin_accessibility.csv', 'destination_accessibility.csv',
                    'inaccessible_od.csv', 'google_maps_od_distance.csv']

    KNOWN_FILES = {'node.csv', 'link.csv', 'demand.csv', 'settings.csv',
                   'mode_type.csv',
                   'validation_report.txt', 'zone_connector_report.csv',
                   'od_failure_trace.csv'}

    def __init__(self, input_dir='.'):
        self.input_dir = os.path.abspath(input_dir)
        self.node_file = os.path.join(self.input_dir, 'node.csv')
        self.link_file = os.path.join(self.input_dir, 'link.csv')
        self.demand_file = os.path.join(self.input_dir, 'demand.csv')
        self.settings_file = os.path.join(self.input_dir, 'settings.csv')
        self.mode_type_file = os.path.join(self.input_dir, 'mode_type.csv')

        self.nodes = None
        self.links = None
        self.demand = None
        self.mode_type = None
        self.is_multiclass = False
        self.class_demands = {}  # {mode_type_name: DataFrame}

        self.all_passed = []
        self.all_errors = []
        self.all_warns = []
        self.all_notes = {}  # {(code, title): [note, ...]}
        self.report = []

    # ---------- main ----------

    def run(self):
        self._head()
        self._inventory_stage1()
        self._inventory_stage2()
        if self.nodes is None or self.links is None:
            self._tail()
            self._save_report()
            return self
        self._level1()
        self._level2()
        self._level3()
        self._level4()
        self._level5()
        self._level6()
        self._level7()
        self._tail()
        self._save_report()
        return self

    # ---------- header / footer ----------

    def _head(self):
        self._w("=" * 60)
        self._w("GMNS NETWORK QUICK CHECK")
        self._w("=" * 60)
        self._w(f"Directory: {self.input_dir}")
        self._w(f"Timestamp: {datetime.now().isoformat(timespec='seconds')}")
        self._w("Mode:      READ-ONLY  (no input files will be modified)")
        self._w("")

    def _tail(self):
        self._w("")
        self._w("=" * 60)
        self._w("SUMMARY")
        self._w("=" * 60)
        self._w(f"  Errors:   {len(self.all_errors)}")
        self._w(f"  Warnings: {len(self.all_warns)}")
        self._w(f"  Passed:   {len(self.all_passed)}")

        if self.all_errors:
            self._w("")
            self._w("=" * 60)
            self._w("ERRORS DETECTED  (review these first)")
            self._w("=" * 60)
            self._print_grouped(self.all_errors)

        if self.all_warns:
            self._w("")
            self._w("=" * 60)
            self._w("WARNINGS DETECTED")
            self._w("=" * 60)
            self._print_grouped(self.all_warns)

        self._w("")
        self._w("This check is READ-ONLY. No input files were modified.")
        self._w("For automatic fixes, copy the prompt at:")
        self._w(f"  {PROMPT_URL}")
        self._w("and use it on a GenAI platform (ChatGPT, Claude, Gemini, ...) along")
        self._w("with your input files.")
        self._w("=" * 60)

    # ---------- inventory ----------

    def _inventory_stage1(self):
        # Detect multi-class mode by looking for mode_type.csv with a demand_file column
        if os.path.exists(self.mode_type_file):
            try:
                self.mode_type = pd.read_csv(self.mode_type_file, encoding='utf-8-sig')
                if 'demand_file' in self.mode_type.columns:
                    self.is_multiclass = True
            except Exception:
                self.mode_type = None

        suffix = "  (multi-class mode)" if self.is_multiclass else ""
        self._w("=" * 60)
        self._w(f"STAGE 1 NETWORK INPUTS{suffix}")
        self._w("=" * 60)

        self._w("Required:")
        self.nodes = self._inv_csv('node.csv', self.node_file, required=True)
        self.links = self._inv_csv('link.csv', self.link_file, required=True)
        if self.is_multiclass:
            self._w(f"  [OK]    {'mode_type.csv':<38} {len(self.mode_type):>6} rows x {len(self.mode_type.columns):>3} cols")

        if self.is_multiclass:
            self._w("")
            self._w("Per-class demand files (from mode_type.csv):")
            self._inv_class_demands()
        else:
            self._w("")
            self._w("Optional:")
            self.demand = self._inv_csv('demand.csv', self.demand_file, required=False)
            self._inv_lookonly('settings.csv', self.settings_file)

        if self.is_multiclass:
            self._w("")
            self._w("Optional:")
            self._inv_lookonly('settings.csv', self.settings_file)

        self._w("")
        self._w("Other files in folder:")
        known_lower = {f.lower() for f in self.KNOWN_FILES | set(self.STAGE2_FILES)}
        if self.is_multiclass and self.mode_type is not None:
            for fname in self.mode_type['demand_file'].dropna().astype(str):
                known_lower.add(fname.lower())
        try:
            others = []
            for f in sorted(os.listdir(self.input_dir)):
                full = os.path.join(self.input_dir, f)
                if os.path.isdir(full):
                    continue
                if f.lower() in known_lower:
                    continue
                others.append(f)
            if others:
                for f in others:
                    self._w(f"  - {f}")
            else:
                self._w("  (none)")
        except Exception:
            self._w("  (could not list)")
        self._w("")

    def _inventory_stage2(self):
        self._w("=" * 60)
        self._w("STAGE 2 ACCESSIBILITY OUTPUTS")
        self._w("=" * 60)
        s2_present = [f for f in self.STAGE2_FILES if os.path.exists(os.path.join(self.input_dir, f))]
        if not s2_present:
            self._w("  [--]    none present (run traffic assignment first)")
        else:
            for f in self.STAGE2_FILES:
                if f in s2_present:
                    self._inv_lookonly(f, os.path.join(self.input_dir, f))
                else:
                    self._w(f"  [--]    {f:<38} not present")
        self._w("")

    def _inv_csv(self, label, path, required):
        if not os.path.exists(path):
            if required:
                self._w(f"  [ERR]   {label:<38} not found")
                self.all_errors.append(("INV", "File Inventory",
                                        f"[{label}] - --- file not found in input folder"))
            else:
                self._w(f"  [--]    {label:<38} not present")
            return None
        try:
            df = pd.read_csv(path, encoding='utf-8-sig')
            self._w(f"  [OK]    {label:<38} {len(df):>6} rows x {len(df.columns):>3} cols")
            return df
        except Exception as e:
            self._w(f"  [ERR]   {label:<38} cannot read: {e}")
            self.all_errors.append(("INV", "File Inventory",
                                    f"[{label}] - --- cannot read: {e}"))
            return None

    def _inv_class_demands(self):
        """List per-class demand files referenced in mode_type.csv and load each."""
        loaded = {}
        for _, row in self.mode_type.iterrows():
            fname = str(row.get('demand_file', '')).strip()
            if not fname or fname.lower() == 'nan':
                continue
            mt = str(row.get('mode_type', row.get('name', ''))).strip() or '?'
            label = f"{fname:<28}({mt})"
            path = os.path.join(self.input_dir, fname)
            if not os.path.exists(path):
                self._w(f"  [ERR]   {label:<38}  not found")
                self.all_errors.append(("INV", "File Inventory",
                                        f"[mode_type.csv] demand_file --- {fname} (mode={mt}) referenced but not found in folder"))
                continue
            try:
                df = pd.read_csv(path, encoding='utf-8-sig')
                self._w(f"  [OK]    {label:<38}  {len(df):>6} rows x {len(df.columns):>3} cols")
                loaded[mt] = df
            except Exception as e:
                self._w(f"  [ERR]   {label:<38}  cannot read: {e}")
                self.all_errors.append(("INV", "File Inventory",
                                        f"[{fname}] - --- cannot read: {e}"))
        self.class_demands = loaded
        if loaded:
            try:
                self.demand = pd.concat(list(loaded.values()), ignore_index=True)
            except Exception:
                pass

    def _inv_lookonly(self, label, path):
        if not os.path.exists(path):
            self._w(f"  [--]    {label:<38} not present")
            return
        try:
            df_head = pd.read_csv(path, encoding='utf-8-sig', nrows=0)
            with open(path, encoding='utf-8-sig') as f:
                n_rows = sum(1 for _ in f) - 1
            self._w(f"  [OK]    {label:<38} {n_rows:>6} rows x {len(df_head.columns):>3} cols")
        except Exception:
            size = os.path.getsize(path)
            self._w(f"  [OK]    {label:<38} {self._fmt_size(size)}")

    @staticmethod
    def _fmt_size(b):
        if b >= 1024 * 1024:
            return f"{b / (1024*1024):.1f} MB"
        if b >= 1024:
            return f"{b / 1024:.0f} KB"
        return f"{b} B"

    @staticmethod
    def _link_geom_bbox(links):
        """Parse LINESTRING WKT in link.csv and return (xmin, xmax, ymin, ymax, n_points)."""
        if 'geometry' not in links.columns:
            return None, None, None, None, 0
        xs, ys = [], []
        for g in links['geometry'].dropna().astype(str):
            up = g.upper()
            if 'LINESTRING' not in up:
                continue
            try:
                lp, rp = g.find('('), g.rfind(')')
                if lp < 0 or rp < 0:
                    continue
                inner = g[lp + 1:rp]
                # MULTILINESTRING etc. may have extra parens
                inner = inner.replace('(', ' ').replace(')', ' ')
                for pt in inner.split(','):
                    parts = pt.strip().split()
                    if len(parts) >= 2:
                        xs.append(float(parts[0]))
                        ys.append(float(parts[1]))
            except Exception:
                continue
        if not xs:
            return None, None, None, None, 0
        return min(xs), max(xs), min(ys), max(ys), len(xs)

    # ---------- level / sub-section emit ----------

    def _lvl(self, n, name):
        self._w("")
        self._w("=" * 60)
        self._w(f"LEVEL {n} --- {name}")
        self._w("=" * 60)

    def _emit(self, code, title, passed=None, errors=None, warns=None, notes=None):
        passed = passed or []
        errors = errors or []
        warns = warns or []
        notes = notes or []
        self._w("")
        self._w(f"{code} --- {title}")
        if passed:
            self._w("[Passed]")
            for p in passed:
                self._w(f"  - {p}")
                self.all_passed.append((code, title, p))
        if errors:
            self._w("[Errors]")
            for e in errors:
                self._w(f"  - {e}")
                self.all_errors.append((code, title, e))
        if warns:
            self._w("[Warnings]")
            for wn in warns:
                self._w(f"  - {wn}")
                self.all_warns.append((code, title, wn))
        if notes:
            self._w("[Note]")
            for n in notes:
                self._w(f"  - {n}")
            self.all_notes[(code, title)] = list(notes)
        if not (passed or errors or warns or notes):
            self._w("  (no findings)")

    @staticmethod
    def _fmt_ids(ids, max_show=10):
        ids_list = list(ids)
        if len(ids_list) <= max_show:
            return str(ids_list)
        return f"{ids_list[:max_show]} (+{len(ids_list) - max_show} more)"

    def _print_grouped(self, items):
        """Print findings grouped by (code, title), replaying notes after each group."""
        order = []
        groups = {}
        for code, title, msg in items:
            key = (code, title)
            if key not in groups:
                order.append(key)
                groups[key] = []
            groups[key].append(msg)
        for key in order:
            code, title = key
            self._w(f"  [{code}] {title}")
            for msg in groups[key]:
                self._w(f"      - {msg}")
            for n in self.all_notes.get(key, []):
                self._w(f"      [Note] {n}")

    def _w(self, line):
        print(line)
        self.report.append(line)

    # ---------- LEVEL 1 ----------

    def _level1(self):
        self._lvl(1, "NODE FILE STRUCTURE & FORWARD STAR")
        df = self.nodes

        # 1A
        passed, errors, warns = [], [], []
        req = ['node_id', 'zone_id', 'x_coord', 'y_coord']
        miss = [c for c in req if c not in df.columns]
        if miss:
            errors.append(f"[node.csv] - --- missing required fields: {miss}")
        else:
            passed.append("All required fields present (node_id, zone_id, x_coord, y_coord)")
        self._emit("1A", "node.csv Required Fields", passed, errors, warns)

        if 'node_id' not in df.columns:
            return

        # 1B
        passed, errors, warns = [], [], []
        if df['node_id'].duplicated().any():
            n = int(df['node_id'].duplicated().sum())
            errors.append(f"[node.csv] node_id --- {n} duplicate node_ids")
        else:
            passed.append("node_id values are unique")
        if (df['node_id'] <= 0).any():
            errors.append("[node.csv] node_id --- contains non-positive values")
        else:
            passed.append("all node_id values positive")
        if not df['node_id'].is_monotonic_increasing:
            warns.append("[node.csv]: node_id --- not strictly increasing (forward-star order)")
        else:
            passed.append("node_id is strictly increasing")
        if 'zone_id' in df.columns:
            zmask = df['node_id'] == df['zone_id']
            n_z = int(zmask.sum())
            n_p = len(df) - n_z
            if n_z == 0:
                errors.append("[node.csv] zone_id --- no zone centroids found (need rows where node_id == zone_id)")
            else:
                z_idx = df.index[zmask].tolist()
                if z_idx and z_idx != list(range(len(z_idx))):
                    warns.append("[node.csv]: zone_id --- zone centroids not in a contiguous block at top")
                else:
                    passed.append(f"{n_z} zone centroids at top as a contiguous block")
            passed.append(f"{len(df)} nodes total ({n_z} zones, {n_p} physical)")
        self._emit("1B", "Structural Rules", passed, errors, warns)

        # 1C
        passed, errors, warns = [], [], []
        if 'zone_id' in df.columns:
            zmask = df['node_id'] == df['zone_id']
            phys = df.loc[~zmask, 'zone_id']
            n_zero = int((phys == 0).sum())
            if n_zero:
                errors.append(f"[node.csv] zone_id --- {n_zero} physical nodes have zone_id = 0 (must be NULL/empty)")
            else:
                passed.append("no physical nodes with zone_id = 0")
        self._emit("1C", "zone_id Cleanup Rule (check only)", passed, errors, warns)

        # 1D — CRS Consistency Check (REPORT ONLY, never modify coordinates)
        passed, errors, warns = [], [], []
        if 'x_coord' in df.columns and 'y_coord' in df.columns:
            nx_min, nx_max = float(df['x_coord'].min()), float(df['x_coord'].max())
            ny_min, ny_max = float(df['y_coord'].min()), float(df['y_coord'].max())
            passed.append(f"node.csv x_coord range: [{nx_min:.4f}, {nx_max:.4f}]")
            passed.append(f"node.csv y_coord range: [{ny_min:.4f}, {ny_max:.4f}]")

            # Detect unit (degrees vs projected meters/feet)
            nx_abs_med = float(df['x_coord'].abs().median())
            unit_node = 'degrees (WGS84)' if nx_abs_med < 360 else 'projected (meters/feet)'
            passed.append(f"node.csv coordinates look like {unit_node}")

            # zone-vs-physical CRS unit comparison within node.csv
            if 'zone_id' in df.columns:
                zmask = df['node_id'] == df['zone_id']
                zx = df.loc[zmask, 'x_coord'].abs()
                px = df.loc[~zmask, 'x_coord'].abs()
                if len(zx) and len(px):
                    z_geo = zx.median() < 360
                    p_geo = px.median() < 360
                    if z_geo != p_geo:
                        errors.append(
                            "[node.csv] x_coord --- CRS mismatch within node.csv: "
                            f"zones look {'degrees' if z_geo else 'projected'}, "
                            f"physical nodes look {'degrees' if p_geo else 'projected'} "
                            "(coordinates not modified)"
                        )
                    else:
                        passed.append("zone vs physical node CRS internally consistent")

            # Cross-check: node coords vs link.csv geometry (parse LINESTRING WKT)
            if self.links is not None and 'geometry' in self.links.columns:
                lx_min, lx_max, ly_min, ly_max, n_pts = self._link_geom_bbox(self.links)
                if n_pts > 0:
                    passed.append(f"link.csv geometry x range: [{lx_min:.4f}, {lx_max:.4f}] (parsed from {n_pts} WKT points)")
                    passed.append(f"link.csv geometry y range: [{ly_min:.4f}, {ly_max:.4f}]")

                    # Unit mismatch
                    lx_abs_med = (abs(lx_min) + abs(lx_max)) / 2
                    unit_link = 'degrees (WGS84)' if lx_abs_med < 360 else 'projected (meters/feet)'
                    if unit_link != unit_node:
                        errors.append(
                            f"[link.csv] geometry --- CRS unit mismatch with node.csv: "
                            f"node looks {unit_node}, link geometry looks {unit_link}"
                        )

                    # Bounding-box overlap check (catches "different network area")
                    n_w = nx_max - nx_min
                    n_h = ny_max - ny_min
                    if n_w > 0 and n_h > 0:
                        x_ov = max(0.0, min(nx_max, lx_max) - max(nx_min, lx_min))
                        y_ov = max(0.0, min(ny_max, ly_max) - max(ny_min, ly_min))
                        x_ov_pct = x_ov / n_w * 100
                        y_ov_pct = y_ov / n_h * 100
                        if x_ov_pct < 50 or y_ov_pct < 50:
                            errors.append(
                                "[link.csv] geometry --- node.csv and link.csv geometry "
                                f"are in different geographic areas "
                                f"(bbox overlap x={x_ov_pct:.1f}%, y={y_ov_pct:.1f}%); "
                                "node and link files likely come from different networks"
                            )
                        else:
                            passed.append(
                                f"node.csv and link.csv geometry overlap spatially "
                                f"(x={x_ov_pct:.0f}%, y={y_ov_pct:.0f}%)"
                            )
                else:
                    warns.append("[link.csv]: geometry --- could not parse any LINESTRING WKT for cross-check")
            elif self.links is not None:
                warns.append("[link.csv]: geometry --- column missing; cannot cross-check node vs link area")
        self._emit("1D", "CRS Consistency Check", passed, errors, warns)

        # 1E
        passed, errors, warns = [], [], []
        triggers = []
        if df['node_id'].duplicated().any():
            triggers.append('node_id not unique')
        if (df['node_id'] <= 0).any():
            triggers.append('node_id not positive')
        if not df['node_id'].is_monotonic_increasing:
            triggers.append('node_id not strictly increasing')
        if 'zone_id' in df.columns:
            zmask = df['node_id'] == df['zone_id']
            z_idx = df.index[zmask].tolist()
            if z_idx and z_idx != list(range(len(z_idx))):
                triggers.append('zone block not contiguous')
        if triggers:
            warns.append(f"[node.csv]: node_id --- reindexing would be triggered ({', '.join(triggers)})")
        else:
            passed.append("no reindexing trigger detected")
        self._emit("1E", "Reindexing Rules (check only)", passed, errors, warns)

    # ---------- LEVEL 2 ----------

    def _level2(self):
        self._lvl(2, "LINK STRUCTURE & REQUIRED FIELDS")
        df = self.links

        # 2A
        passed, errors, warns = [], [], []
        req = ['link_id', 'from_node_id', 'to_node_id', 'length',
               'free_speed', 'lanes', 'capacity', 'geometry']
        miss = [c for c in req if c not in df.columns]
        if miss:
            errors.append(f"[link.csv] - --- missing required fields: {miss}")
        else:
            passed.append("all required fields present")
        if 'link_id' in df.columns:
            n_dup = int(df['link_id'].duplicated().sum())
            if n_dup:
                errors.append(f"[link.csv] link_id --- {n_dup} duplicate link_ids")
            else:
                passed.append("link_id values are unique")
        if self.nodes is not None and 'node_id' in self.nodes.columns:
            node_ids = set(self.nodes['node_id'].dropna().astype(int))
            for fld in ['from_node_id', 'to_node_id']:
                if fld in df.columns:
                    bad = ~df[fld].isin(node_ids)
                    n = int(bad.sum())
                    if n:
                        sample = df.loc[bad, fld].head(5).tolist()
                        errors.append(f"[link.csv] {fld} --- {n} links reference unknown nodes (e.g. {sample})")
                    else:
                        passed.append(f"all {fld} values exist in node.csv")
        if 'length' in df.columns:
            n_bad = int((df['length'].fillna(-1) <= 0).sum())
            if n_bad:
                errors.append(f"[link.csv] length --- {n_bad} rows have length <= 0")
            else:
                passed.append(f"length range: {df['length'].min():.2f} - {df['length'].max():.2f}")
        self._emit("2A", "link.csv Required Fields", passed, errors, warns)

        # 2B
        passed, errors, warns = [], [], []
        if 'geometry' not in df.columns:
            warns.append("[link.csv]: geometry --- column missing (auto-generation handled by fix prompt)")
        else:
            n_null = int(df['geometry'].isna().sum())
            if n_null:
                warns.append(f"[link.csv]: geometry --- {n_null} rows have null geometry")
            else:
                passed.append("geometry column populated")
        if (self.nodes is not None and
                all(c in self.nodes.columns for c in ['x_coord', 'y_coord', 'node_id']) and
                all(c in df.columns for c in ['from_node_id', 'to_node_id'])):
            coords = dict(zip(self.nodes['node_id'].astype(int),
                              zip(self.nodes['x_coord'], self.nodes['y_coord'])))
            xs, ys = [], []
            for _, r in df[['from_node_id', 'to_node_id']].dropna().iterrows():
                f_id, t_id = int(r['from_node_id']), int(r['to_node_id'])
                if f_id in coords:
                    xs.append(coords[f_id][0]); ys.append(coords[f_id][1])
                if t_id in coords:
                    xs.append(coords[t_id][0]); ys.append(coords[t_id][1])
            if xs and ys:
                nx, ny = self.nodes['x_coord'], self.nodes['y_coord']
                n_w = nx.max() - nx.min()
                n_h = ny.max() - ny.min()
                l_w = max(xs) - min(xs)
                l_h = max(ys) - min(ys)
                if n_w and n_h and (l_w / n_w < 0.5 or l_h / n_h < 0.5):
                    warns.append("[link.csv]: - --- link endpoints span much smaller area than node.csv; possible mismatch")
                else:
                    passed.append("link endpoints align spatially with node coordinates")
        self._emit("2B", "Geometry (LINESTRING WKT) Auto-Generation", passed, errors, warns)

        # 2D
        passed, errors, warns = [], [], []
        for col in ['link_type', 'link_type_name', 'dir_flag', 'allowed_uses']:
            if col not in df.columns:
                warns.append(f"[link.csv]: {col} --- optional GMNS column missing")
            else:
                passed.append(f"{col} present")
        self._emit("2D", "Other Expected GMNS Attributes", passed, errors, warns)

        # 2E
        passed, errors, warns = [], [], []
        if all(c in df.columns for c in ['from_node_id', 'to_node_id']):
            srt = df.sort_values(['from_node_id', 'to_node_id']).reset_index(drop=True)
            if not srt.equals(df.reset_index(drop=True)):
                warns.append("[link.csv]: - --- rows not sorted by (from_node_id, to_node_id)")
            else:
                passed.append("link table is sorted by (from_node_id, to_node_id)")
        self._emit("2E", "Sorting Requirement", passed, errors, warns)

        # 2F
        passed, errors, warns = [], [], []
        if (self.nodes is not None and 'zone_id' in self.nodes.columns and
                all(c in df.columns for c in ['from_node_id', 'to_node_id'])):
            cents = set(self.nodes.loc[self.nodes['node_id'] == self.nodes['zone_id'], 'node_id'].astype(int))
            outbound = int(df['from_node_id'].isin(cents).sum())
            inbound = int(df['to_node_id'].isin(cents).sum())
            passed.append(f"{outbound} outbound connectors, {inbound} inbound connectors")
        self._emit("2F", "Zone Connector Rules (counts)", passed, errors, warns)

    # ---------- LEVEL 3 ----------

    def _level3(self):
        self._lvl(3, "NETWORK ATTRIBUTES (DUAL UNITS & FORMATTING)")
        df = self.links

        # 3A
        passed, errors, warns = [], [], []
        if 'free_speed' in df.columns:
            v = df['free_speed'].dropna()
            if len(v):
                n = int(((v % 5) != 0).sum())
                if n:
                    warns.append(f"[link.csv]: free_speed --- {n} rows not rounded to nearest 5 km/h")
                else:
                    passed.append("free_speed rounded to nearest 5 km/h")
        if 'vdf_free_speed_mph' not in df.columns:
            warns.append("[link.csv]: vdf_free_speed_mph --- imperial speed column missing")
        else:
            passed.append("vdf_free_speed_mph present")
        self._emit("3A", "Speed Fields", passed, errors, warns)

        # 3B
        passed, errors, warns = [], [], []
        if 'vdf_length_mi' not in df.columns:
            warns.append("[link.csv]: vdf_length_mi --- imperial length column missing")
        else:
            passed.append("vdf_length_mi present")
        self._emit("3B", "Length Fields", passed, errors, warns)

        # 3C
        passed, errors, warns = [], [], []
        if 'vdf_fftt' not in df.columns:
            warns.append("[link.csv]: vdf_fftt --- free-flow travel time column missing")
        else:
            passed.append("vdf_fftt present")
        self._emit("3C", "Free-Flow Travel Time (FFTT)", passed, errors, warns)

        # 3D
        passed, errors, warns = [], [], []
        for fld, lo, hi in [('vdf_alpha', 0.1, 2.0), ('vdf_beta', 1.0, 10.0)]:
            if fld in df.columns:
                v = df[fld].dropna()
                if len(v):
                    n = int(((v < lo) | (v > hi)).sum())
                    if n:
                        warns.append(f"[link.csv]: {fld} --- {n} rows outside typical range [{lo}, {hi}]")
                    else:
                        passed.append(f"{fld} within typical range")
            else:
                warns.append(f"[link.csv]: {fld} --- missing (default would be applied in fix)")
        self._emit("3D", "VDF Parameters", passed, errors, warns)

    # ---------- LEVEL 4 ----------

    def _level4(self):
        suffix = "  (multi-class mode)" if self.is_multiclass else ""
        self._lvl(4, "DEMAND & ZONE CONSISTENCY" + suffix)

        if self.is_multiclass:
            self._level4_multiclass()
            return

        if self.demand is None:
            self._emit("4A", "demand.csv Required Fields",
                       passed=["demand.csv not provided -- Level 4 skipped"])
            return

        df = self.demand

        # 4A
        passed, errors, warns = [], [], []
        req = ['o_zone_id', 'd_zone_id', 'volume']
        miss = [c for c in req if c not in df.columns]
        if miss:
            errors.append(f"[demand.csv] - --- missing required fields: {miss}")
            self._emit("4A", "demand.csv Required Fields", passed, errors, warns)
            return
        passed.append("demand.csv has required fields (o_zone_id, d_zone_id, volume)")
        n_neg = int((df['volume'] < 0).sum())
        if n_neg:
            errors.append(f"[demand.csv] volume --- {n_neg} rows with negative volume")
        else:
            passed.append(f"all volumes non-negative ({len(df)} OD pairs, total {df['volume'].sum():.0f})")
        self._emit("4A", "demand.csv Required Fields", passed, errors, warns)

        # 4B
        passed, errors, warns = [], [], []
        if self.nodes is not None and 'zone_id' in self.nodes.columns:
            cents = set(self.nodes.loc[self.nodes['node_id'] == self.nodes['zone_id'],
                                       'zone_id'].astype(int))
            for fld in ['o_zone_id', 'd_zone_id']:
                bad = ~df[fld].isin(cents)
                n = int(bad.sum())
                if n:
                    errors.append(f"[demand.csv] {fld} --- {n} rows reference zones not in node.csv")
                else:
                    passed.append(f"all {fld} values exist as zone centroids in node.csv")
        self._emit("4B", "Demand-Connector Cross-Reference", passed, errors, warns)

    def _level4_multiclass(self):
        """Level 4 in multi-class mode: check each per-class demand file."""
        if not self.class_demands:
            self._emit("4A", "Per-class demand files",
                       errors=["[mode_type.csv] demand_file --- no per-class demand files could be loaded"])
            return

        # 4A: required fields and value sanity per class
        passed, errors, warns = [], [], []
        total_pairs = 0
        total_volume = 0.0
        for mt, df in self.class_demands.items():
            req = ['o_zone_id', 'd_zone_id', 'volume']
            miss = [c for c in req if c not in df.columns]
            if miss:
                errors.append(f"[{mt} demand] - --- missing required fields: {miss}")
                continue
            n_neg = int((df['volume'] < 0).sum())
            if n_neg:
                errors.append(f"[{mt} demand] volume --- {n_neg} rows with negative volume")
            total_pairs += len(df)
            total_volume += float(df['volume'].sum())
            passed.append(f"[{mt}] {len(df)} OD pairs, total volume {df['volume'].sum():.0f}")
        passed.append(f"combined: {total_pairs} OD pairs across {len(self.class_demands)} classes, total demand {total_volume:.0f}")
        notes = [f"Demand files: {list(self.class_demands.keys())}"]
        self._emit("4A", "Per-class demand files (required fields)",
                   passed, errors, warns, notes=notes)

        # 4B: per-class zone cross-reference
        if self.nodes is None or 'zone_id' not in self.nodes.columns:
            self._emit("4B", "Per-class demand-zone cross-reference",
                       passed=["node.csv has no zone_id -- cross-reference skipped"])
            return
        cents = set(self.nodes.loc[self.nodes['node_id'] == self.nodes['zone_id'],
                                   'zone_id'].astype(int))
        passed, errors, warns = [], [], []
        for mt, df in self.class_demands.items():
            if 'o_zone_id' not in df.columns or 'd_zone_id' not in df.columns:
                continue
            ok_class = True
            for fld in ['o_zone_id', 'd_zone_id']:
                bad = ~df[fld].isin(cents)
                n = int(bad.sum())
                if n:
                    errors.append(f"[{mt} demand] {fld} --- {n} rows reference zones not in node.csv")
                    ok_class = False
            if ok_class:
                passed.append(f"[{mt}] all OD zone references exist in node.csv")
        self._emit("4B", "Per-class demand-zone cross-reference",
                   passed, errors, warns)

    # ---------- LEVEL 5 ----------

    def _level5(self):
        suffix = "  (multi-class mode)" if self.is_multiclass else ""
        self._lvl(5, "ZONE CONNECTOR REPORT" + suffix)
        nodes = self.nodes
        links = self.links
        if nodes is None or 'zone_id' not in nodes.columns:
            self._emit("5A", "Zone Connector Report",
                       passed=["no zone_id column in node.csv -- Level 5 skipped"])
            return

        zones = nodes.loc[nodes['node_id'] == nodes['zone_id'], ['node_id', 'zone_id']].copy()
        if len(zones) == 0:
            self._emit("5A", "Zone Connector Report",
                       errors=["[node.csv] zone_id --- no zone centroids found"])
            return

        prod = self.demand.groupby('o_zone_id')['volume'].sum().to_dict() if self.demand is not None else {}
        attr = self.demand.groupby('d_zone_id')['volume'].sum().to_dict() if self.demand is not None else {}
        out_cnt = links['from_node_id'].value_counts() if 'from_node_id' in links.columns else pd.Series(dtype=int)
        in_cnt = links['to_node_id'].value_counts() if 'to_node_id' in links.columns else pd.Series(dtype=int)

        rows, no_out, no_in, prod_no, attr_no = [], [], [], [], []
        for _, z in zones.iterrows():
            zid = int(z['zone_id'])
            o, i = int(out_cnt.get(zid, 0)), int(in_cnt.get(zid, 0))
            p, a = float(prod.get(zid, 0.0)), float(attr.get(zid, 0.0))
            flags = []
            if o == 0:
                flags.append('NO_OUT_CONN'); no_out.append(zid)
            if i == 0:
                flags.append('NO_IN_CONN'); no_in.append(zid)
            if p > 0 and o == 0:
                flags.append('PROD_NO_OUT'); prod_no.append(zid)
            if a > 0 and i == 0:
                flags.append('ATTR_NO_IN'); attr_no.append(zid)
            rows.append({
                'zone_id': zid,
                'centroid_node_id': int(z['node_id']),
                'out_conn_count': o, 'in_conn_count': i,
                'total_production': p, 'total_attraction': a,
                'flags': ';'.join(flags),
            })

        passed, errors, warns = [], [], []
        if no_out:
            errors.append(f"[link.csv] connectors --- no outbound ({len(no_out)} zones): {self._fmt_ids(no_out)}")
        else:
            passed.append("all zones have outbound connectors")
        if no_in:
            errors.append(f"[link.csv] connectors --- no inbound ({len(no_in)} zones): {self._fmt_ids(no_in)}")
        else:
            passed.append("all zones have inbound connectors")
        if prod_no:
            errors.append(f"[demand.csv] o_zone_id --- production but no outbound ({len(prod_no)} zones): {self._fmt_ids(prod_no)}")
        if attr_no:
            errors.append(f"[demand.csv] d_zone_id --- attraction but no inbound ({len(attr_no)} zones): {self._fmt_ids(attr_no)}")

        out_path = os.path.join(self.input_dir, 'zone_connector_report.csv')
        try:
            pd.DataFrame(rows).to_csv(out_path, index=False)
            passed.append(f"wrote zone_connector_report.csv ({len(rows)} zones)")
        except Exception as e:
            warns.append(f"[output]: zone_connector_report.csv --- could not write: {e}")

        notes = []
        if no_out or no_in or prod_no or attr_no:
            notes.append("These may be intentional if the network is partial (origin-only or destination-only zones).")
            notes.append("If by design, ignore. Otherwise check zone_connector_report.csv 'flags' column.")

        self._emit("5A", "Zone Connector Report", passed, errors, warns, notes=notes)

        # 5B (lightweight: defer full graph component analysis to fix prompt)
        self._emit("5B", "Connected Component Analysis",
                   passed=["delegated to GenAI fix prompt for full component computation"])

        # 5C (only emit if failures exist)
        if no_out or no_in or prod_no or attr_no:
            if self.is_multiclass:
                classes = list(self.class_demands.keys())
                warn_msg = (
                    f"[per-class demand] - --- structural failures detected across "
                    f"{len(classes)} class(es) {classes}; fix prompt can generate "
                    f"od_failure_trace.csv per class"
                )
                notes = [
                    "Failures may differ per class if classes use different allowed_uses (e.g., truck vs auto).",
                    "Re-run the fix prompt with each class's demand file separately for class-specific traces.",
                ]
            else:
                warn_msg = (
                    "[demand.csv] - --- structural failures detected; fix prompt can "
                    "generate od_failure_trace.csv"
                )
                notes = []
            self._emit("5C", "OD Failure Trace (sample)",
                       warns=[warn_msg], notes=notes)
        else:
            self._emit("5C", "OD Failure Trace (sample)",
                       passed=["no structural OD failures detected"])

    # ---------- LEVEL 6 ----------

    def _level6(self):
        self._lvl(6, "ACCESSIBILITY CHECK (Stage 2)")
        present = [f for f in self.STAGE2_FILES if os.path.exists(os.path.join(self.input_dir, f))]
        missing = [f for f in self.STAGE2_FILES if f not in present]

        # 6A
        passed, errors, warns = [], [], []
        for f in self.STAGE2_FILES:
            if f in present:
                passed.append(f"{f} present")
            else:
                warns.append(f"[{f}]: - --- not present")
        self._emit("6A", "Required Accessibility Output Files", passed, errors, warns)

        # 6B
        passed, errors, warns = [], [], []
        if not present:
            warns.append("[stage2]: - --- no Stage 2 files attached; Level 6 path-reasonableness analysis cannot run")
        else:
            passed.append(f"{len(present)} of 4 Stage 2 files attached")
        self._emit("6B", "FILE ATTACHMENT GUARD", passed, errors, warns)

        # 6C
        passed, errors, warns = [], [], []
        if present and missing:
            warns.append(f"[stage2]: - --- partial attachment: missing {missing}")
        elif present and not missing:
            passed.append("all 4 Stage 2 files present")
        self._emit("6C", "PARTIAL ATTACHMENT HANDLING", passed, errors, warns)

        # 6D / 6E / 6F: defer detailed analysis to GenAI prompt
        self._emit("6D", "Inaccessible Zone Identification",
                   passed=["delegated to GenAI fix prompt"])
        self._emit("6E", "Path Reasonableness (Google Maps Comparison)",
                   passed=["delegated to GenAI fix prompt"])
        self._emit("6F", "Cross-Reference with Stage 1",
                   passed=["delegated to GenAI fix prompt"])

    # ---------- LEVEL 7 ----------

    def _level7(self):
        self._lvl(7, "OPTIONAL ODME FIELDS & SETTINGS")

        # 7A
        passed, errors, warns = [], [], []
        df = self.links
        any_present = False
        for fld in ['obs_volume', 'ref_volume', 'coverage']:
            if fld in df.columns:
                any_present = True
                v = df[fld].dropna()
                if len(v) and (v < 0).any():
                    warns.append(f"[link.csv]: {fld} --- contains negative values")
                elif len(v):
                    passed.append(f"{fld} range [{v.min():.2f}, {v.max():.2f}]")
        if not any_present:
            passed.append("no ODME fields present (obs_volume / ref_volume / coverage)")
        self._emit("7A", "ODME Link Fields (range-check only)", passed, errors, warns)

        # 7B
        passed, errors, warns = [], [], []
        if os.path.exists(self.settings_file):
            try:
                s = pd.read_csv(self.settings_file)
                if 'odme_mode' in s.columns:
                    val = s['odme_mode'].iloc[0] if len(s) else 0
                    passed.append(f"settings.csv present, odme_mode = {val}")
                else:
                    warns.append("[settings.csv]: odme_mode --- column not found")
            except Exception as e:
                warns.append(f"[settings.csv]: - --- could not parse: {e}")
        else:
            passed.append("settings.csv not present (ODME disabled by default)")
        self._emit("7B", "ODME Activation (settings.csv)", passed, errors, warns)

    # ---------- save ----------

    def _save_report(self):
        out = os.path.join(self.input_dir, 'validation_report.txt')
        self._w("")
        self._w("Report saved: validation_report.txt")
        try:
            with open(out, 'w', encoding='utf-8') as f:
                f.write('\n'.join(self.report))
                f.write('\n')
        except Exception as e:
            print(f"  [WARNING] could not save validation_report.txt: {e}")


def quick_check(input_dir=None):
    """
    Read-only structural quick-check of GMNS input files in the current folder.

    Reads (from input_dir, default = current working directory):
        node.csv, link.csv (required)
        demand.csv, settings.csv (optional)
        Stage 2 accessibility outputs if present.

    Writes (in the same folder):
        validation_report.txt
        zone_connector_report.csv

    Does NOT modify any input files. For automatic fixes, copy the prompt at
    https://github.com/hhhhhenanZ/gmns_ready/wiki/GMNS-Network-Validator-Prompt
    and use it on a GenAI platform.

    Example
    -------
    >>> import gmns_ready as gr
    >>> gr.quick_check()
    """
    if input_dir is None:
        input_dir = os.getcwd()
    return QuickChecker(input_dir).run()


def main():
    quick_check(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())


if __name__ == '__main__':
    main()
