"""Braided flow-diverter model. Lengths in mm, angles to the stent axis."""
from dataclasses import dataclass
import math

RATED_DIAMETERS: tuple[float, ...] = tuple(round(2.5 + 0.25 * k, 2) for k in range(11))  # 2.5 … 5.0
RATED_LENGTHS: tuple[int, ...] = (10, 12, 14, 16, 18, 20, 25, 30, 35)


@dataclass(frozen=True)
class BraidedDevice:
    diameter: float               # rated outer diameter
    length: float                 # rated length (at rated diameter)
    n_wires: int = 48
    wire_diameter: float = 0.030
    braid_angle_deg: float = 70.0  # wire angle to the axis at rated diameter
    # Largest elastic bending strain the wire may take. 0.08 is an assumption (the recoverable strain usually
    # quoted for superelastic nitinol); Pipeline wires are cobalt-chromium / platinum-tungsten and would be
    # stiffer. Replace with the real alloy's value when known.
    max_wire_strain: float = 0.08

    @property
    def wire_radius(self) -> float:
        return self.wire_diameter / 2

    @property
    def min_bend_radius(self) -> float:
        """Tightest radius the wire centre line may bend to: wire radius / max strain."""
        return self.wire_radius / self.max_wire_strain

    @property
    def rated_envelope_radius(self) -> float:
        """Radius of the surface through the wire centres at rated diameter."""
        return self.diameter / 2 - self.wire_radius

    @property
    def wire_length(self) -> float:
        return self.length / math.cos(math.radians(self.braid_angle_deg))

    def helix_angle(self, envelope_radius: float) -> float:
        """Wire angle to the axis (radians) when the braid is opened to `envelope_radius`.
        Wire segments keep their length, so the circumferential part scales with the radius."""
        s = math.sin(math.radians(self.braid_angle_deg)) * envelope_radius / self.rated_envelope_radius
        return math.asin(min(1.0, s))

    def deployed_length(self, envelope_radius: float) -> float:
        return self.wire_length * math.cos(self.helix_angle(envelope_radius))
