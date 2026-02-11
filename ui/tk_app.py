"""Minimal Tkinter playground for the pynest library.

This UI is intentionally simple: it allows loading input files, running nesting,
and visualizing the result on a canvas. All heavy lifting is done in the
`pynest` library itself.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List

import pynest
from pynest.geometry.types import Polygon


class PynestApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("pynest playground")
        self.geometry("1000x700")

        self.parts: List[Polygon] = []
        self.sheets: List[Polygon] = []
        self.nest_result = None

        # Rotation toggle (default: disabled)
        self.rotations_enabled_var = tk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self) -> None:
        toolbar = tk.Frame(self)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        btn_load_svg = tk.Button(toolbar, text="Add SVG Parts", command=self.load_svg_parts)
        btn_load_svg.pack(side=tk.LEFT, padx=4, pady=4)

        btn_load_dxf = tk.Button(toolbar, text="Add DXF Parts", command=self.load_dxf_parts)
        btn_load_dxf.pack(side=tk.LEFT, padx=4, pady=4)

        btn_load_sheet = tk.Button(toolbar, text="Load Sheet SVG", command=self.load_sheet_svg)
        btn_load_sheet.pack(side=tk.LEFT, padx=4, pady=4)

        btn_run = tk.Button(toolbar, text="Run Nesting", command=self.run_nesting)
        btn_run.pack(side=tk.LEFT, padx=4, pady=4)

        # Rotation toggle.
        chk_rotations = tk.Checkbutton(
            toolbar,
            text="Enable Rotations",
            variable=self.rotations_enabled_var,
        )
        chk_rotations.pack(side=tk.LEFT, padx=8)

        self.canvas = tk.Canvas(self, bg="white")
        self.canvas.pack(fill=tk.BOTH, expand=True)

    def load_svg_parts(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("SVG files", "*.svg"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            new_parts = pynest.load_parts_from_svg(path)
            self.parts.extend(new_parts)
            messagebox.showinfo(
                "pynest",
                f"Added {len(new_parts)} parts from SVG.\nTotal parts: {len(self.parts)}",
            )
        except Exception as exc:  # pragma: no cover - UI error path
            messagebox.showerror("Error", f"Failed to load SVG: {exc}")

    def load_dxf_parts(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("DXF files", "*.dxf"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            new_parts = pynest.load_parts_from_dxf(path)
            self.parts.extend(new_parts)
            messagebox.showinfo(
                "pynest",
                f"Added {len(new_parts)} parts from DXF.\nTotal parts: {len(self.parts)}",
            )
        except Exception as exc:  # pragma: no cover - UI error path
            messagebox.showerror("Error", f"Failed to load DXF: {exc}")

    def load_sheet_svg(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("SVG files", "*.svg"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            sheets = pynest.load_parts_from_svg(path)
            if not sheets:
                raise ValueError("No polygons found in sheet SVG")
            self.sheets = sheets
            messagebox.showinfo(
                "pynest",
                f"Loaded {len(self.sheets)} sheet polygon(s) from SVG.",
            )
        except Exception as exc:  # pragma: no cover - UI error path
            messagebox.showerror("Error", f"Failed to load sheet SVG: {exc}")

    def run_nesting(self) -> None:
        if not self.parts:
            messagebox.showwarning("pynest", "Load parts before nesting.")
            return

        if not self.sheets:
            # TODO: provide UI for defining sheets; for now, use a single default sheet
            from pynest.geometry.types import rect

            self.sheets = [rect(0, 0, 1000, 600)]

        try:
            enable_rot = self.rotations_enabled_var.get()

            print(
                f"[UI] Nesting {len(self.parts)} parts onto {len(self.sheets)} "
                f"sheet(s) with rotations={'enabled' if enable_rot else 'disabled'}..."
            )

            options = pynest.NestingOptions(
                blade_thickness=0.0, enable_rotations=enable_rot
            )
            self.nest_result = pynest.nest(self.parts, self.sheets, options=options)
            print(f"[UI] Nesting complete, placed {len(self.nest_result.placed)} parts.")

            # Export SVG string and log it for terminal visibility.
            svg = pynest.export_svg(self.nest_result, self.sheets)
            print("[UI] --- Nested SVG output ---")
            print(svg)
            print("[UI] --- end of SVG ---")

            self.draw_layout()

            # Also show the SVG in a simple text window for easy copy/paste.
            self.show_svg_window(svg)
        except Exception as exc:  # pragma: no cover - UI error path
            messagebox.showerror("Error", f"Nesting failed: {exc}")

    def draw_layout(self) -> None:
        self.canvas.delete("all")
        if not self.nest_result or not self.nest_result.placed:
            return

        # Compute a simple bounding box over all placed polygons to derive a
        # canvas transform.
        xs = []
        ys = []
        for placed in self.nest_result.placed:
            for x, y in placed.polygon.points:
                xs.append(x)
                ys.append(y)
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        padding = 20
        width = max(self.canvas.winfo_width() - 2 * padding, 1)
        height = max(self.canvas.winfo_height() - 2 * padding, 1)

        span_x = max_x - min_x or 1.0
        span_y = max_y - min_y or 1.0
        scale = min(width / span_x, height / span_y)

        def world_to_canvas(x: float, y: float) -> tuple[float, float]:
            # Flip Y for screen coordinates.
            cx = padding + (x - min_x) * scale
            cy = padding + height - (y - min_y) * scale
            return cx, cy

        for placed in self.nest_result.placed:
            coords = []
            for x, y in placed.polygon.points:
                cx, cy = world_to_canvas(x, y)
                coords.extend([cx, cy])
            if len(coords) >= 4:
                self.canvas.create_polygon(
                    *coords,
                    outline="black",
                    fill="",
                )

    def show_svg_window(self, svg: str) -> None:
        win = tk.Toplevel(self)
        win.title("Nested SVG")
        text = tk.Text(win, wrap="none")
        text.insert("1.0", svg)
        text.pack(fill=tk.BOTH, expand=True)


def main() -> None:
    app = PynestApp()
    app.mainloop()


if __name__ == "__main__":  # pragma: no cover - manual launch only
    main()
