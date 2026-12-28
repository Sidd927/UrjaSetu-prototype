"""Evidence classes, maturity labels and the actuation boundary.

Every number the product shows carries one of the evidence classes. The interface register says what is real about each
way of reaching a battery; the product may only act on interfaces marked SIMULATED_ONLY.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any


class Evidence(StrEnum):
    REAL_PUBLIC = "REAL PUBLIC DATA"
    SYNTHETIC = "SYNTHETIC"
    SIMULATED = "SIMULATED"
    ASSUMED = "ASSUMED"
    DERIVED = "DERIVED FROM SIMULATED DATA"
    ILLUSTRATIVE = "ILLUSTRATIVE"
    UNAVAILABLE = "UNAVAILABLE"


class Maturity(StrEnum):
    TESTED = "IMPLEMENTED AND TESTED"
    SIMULATED = "SIMULATED ONLY"
    NOT_FIELD_VALIDATED = "IMPLEMENTED BUT NOT FIELD-VALIDATED"
    PARTIAL = "PARTIALLY IMPLEMENTED"
    PROPOSED = "PROPOSED"
    NOT_IMPLEMENTED = "NOT IMPLEMENTED"
    EXTERNAL = "EXTERNAL DEPENDENCY"
    UNKNOWN = "UNKNOWN"


class InterfaceStatus(StrEnum):
    CONFIRMED = "Confirmed interface"
    MANUFACTURER = "Manufacturer-supported but not connected"
    PROPOSED_SENSING = "Proposed sensing concept"
    PROPOSED_CONTROL = "Proposed control concept"
    SIMULATED_ONLY = "Simulated only"
    REJECTED = "Rejected"
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class Interface:
    key: str
    name: str
    status: InterfaceStatus
    what_it_does: str
    what_it_cannot_do: str
    source: str


INTERFACES: tuple[Interface, ...] = (
    Interface(
        "household_action",
        "Household switches off the socket feeding the inverter",
        InterfaceStatus.SIMULATED_ONLY,
        "The inverter sees no input and carries the backed-up circuit from the battery, as in a power cut.",
        "Cannot be verified or ended remotely. Forgetting to switch back drains the battery.",
        "PHYSICAL_FEASIBILITY_AND_SAFETY.md, EP-1",
    ),
    Interface(
        "certified_plug",
        "BIS-marked 16 A plug-in smart plug on the inverter's input",
        InterfaceStatus.PROPOSED_CONTROL,
        "Opens the input for a set time and recloses by its own timer. Meters the input.",
        "Works only if the inverter plugs into a socket. Cannot delay recharge without leaving the home on battery.",
        "PHYSICAL_FEASIBILITY_AND_SAFETY.md, EP-2; S-40",
    ),
    Interface(
        "maker_mode",
        "Battery mode in the inverter maker's own app or firmware",
        InterfaceStatus.MANUFACTURER,
        "Livguard, Microtek and V-Guard describe a mains cut-off in their own apps. Firmware could also delay recharge.",
        "No agreement, no public programming interface and no test exist. Remote use away from the home is unconfirmed.",
        "S-23, S-24, S-25",
    ),
    Interface(
        "battery_monitor",
        "Shunt-based battery monitor (voltage, current, temperature)",
        InterfaceStatus.PROPOSED_SENSING,
        "Counts charge in and out, which gives state of charge with drift, and shows backed-up load during an event.",
        "Needs work at the battery terminal by a qualified person, with a fuse. No unit has been built or tested.",
        "S-41, S-42",
    ),
    Interface(
        "ct_clamp",
        "Clamp current sensor on the inverter's output or input",
        InterfaceStatus.PROPOSED_SENSING,
        "Measures current in the backed-up circuit, so load can be estimated.",
        "Does not measure state of charge, battery health or remaining backup.",
        "Engineering judgement",
    ),
    Interface(
        "home_relay",
        "Home-made relay in the mains wiring",
        InterfaceStatus.REJECTED,
        "Nothing. This was the first idea in the project.",
        "Uncertified mains switching: shock, fire and liability.",
        "PHYSICAL_FEASIBILITY_AND_SAFETY.md, EP-X",
    ),
    Interface(
        "grid_export",
        "Export from the home to the street",
        InterfaceStatus.REJECTED,
        "Nothing. A standard home inverter is not a grid-tied device.",
        "Would need a grid-tied inverter, protection, approvals and an agreement.",
        "PHYSICAL_FEASIBILITY_AND_SAFETY.md, EP-7",
    ),
    Interface(
        "messaging",
        "Calls and texts to households",
        InterfaceStatus.SIMULATED_ONLY,
        "Plans the message, the time and the reply.",
        "No number is stored and nothing is sent.",
        "src/urjasetu/notify.py",
    ),
    Interface(
        "discom_scada",
        "DISCOM control room, smart meters or outage system",
        InterfaceStatus.UNKNOWN,
        "Would supply transformer loading and metered import.",
        "No DISCOM has been contacted.",
        "None",
    ),
)


def interface_register() -> list[dict[str, Any]]:
    return [{**asdict(i), "status": i.status.value} for i in INTERFACES]
