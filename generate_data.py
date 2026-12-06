"""
Synthetic data generator for the Data Center Operations project.

Creates six CSV files that follow the star schema designed for the project:

    sites.csv         1 row = 1 data center
    technicians.csv   1 row = 1 technician
    equipment.csv     1 row = 1 physical unit
    sla_policy.csv    1 row = 1 priority
    tickets.csv       1 row = 1 ticket (fact table)
    timesheet.csv     1 row = 1 technician on 1 day

All data is fictitious. The generator uses a fixed random seed, so running it
again produces exactly the same files.

Usage:
    python generate_data.py            # writes the CSVs to ./data
    python generate_data.py --out raw  # writes them to ./raw
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
YEAR_START = pd.Timestamp("2026-01-01")
YEAR_END = pd.Timestamp("2026-12-31 23:59:59")
rng = np.random.default_rng(SEED)

# ---------------------------------------------------------------------------
# Dimensions
# ---------------------------------------------------------------------------
SITES = pd.DataFrame(
    {
        "site_id": ["SP01", "CP01", "RJ01"],
        "site_name": ["DC São Paulo", "DC Campinas", "DC Rio de Janeiro"],
        "city": ["São Paulo", "Campinas", "Rio de Janeiro"],
    }
)

SLA_POLICY = pd.DataFrame(
    {
        "priority": ["P1", "P2", "P3", "P4"],
        "resolution_hours": [4, 8, 24, 72],
        "first_response_hours": [0.5, 1, 4, 8],
    }
)

SHIFTS = {"morning": (6, 14), "afternoon": (14, 22), "night": (22, 30)}  # night ends 06:00 next day

TECH_PLAN = {  # site -> list of shifts, one entry per technician
    "SP01": ["morning"] * 3 + ["afternoon"] * 3 + ["night"] * 2,
    "CP01": ["morning"] * 2 + ["afternoon"] * 2 + ["night"] * 1,
    "RJ01": ["morning"] * 2 + ["afternoon"] * 1 + ["night"] * 1,
}

FIRST_NAMES = [
    "Ana", "Bruno", "Carla", "Diego", "Eduarda", "Felipe", "Gabriela", "Henrique",
    "Isabela", "João", "Larissa", "Marcos", "Natália", "Otávio", "Paula", "Rafael",
    "Sofia", "Thiago", "Vanessa", "William",
]
LAST_NAMES = ["Silva", "Santos", "Oliveira", "Souza", "Lima", "Costa", "Pereira", "Almeida", "Rocha", "Martins"]

EQUIPMENT_TYPES = {
    # type: (models, units per site, failure types, resolution factor)
    "UPS": (["PowerGuard X200", "VoltSafe 900"], 10, ["battery failure", "overload alarm", "bypass fault"], 1.1),
    "Chiller": (["CoolMax C5", "ArcticFlow 3"], 4, ["high temperature", "compressor fault", "refrigerant leak"], 1.3),
    "CRAC": (["AirCore 40", "AirCore 60"], 8, ["airflow alarm", "humidity alarm", "fan failure"], 1.1),
    "PDU": (["RackPower 16A", "RackPower 32A"], 40, ["breaker trip", "power reading error"], 0.7),
    "Server": (["Atlas R740", "Atlas R760"], 120, ["disk failure", "memory error", "power supply failure"], 0.9),
    "Switch": (["NetCore 48", "NetCore 96"], 12, ["port down", "firmware issue", "link flapping"], 0.8),
    "Generator": (["DieselPro 500"], 2, ["start failure", "fuel alarm"], 1.4),
}

PRIORITY_BY_TYPE = {  # probability of P1, P2, P3, P4
    "UPS": [0.20, 0.35, 0.30, 0.15],
    "Chiller": [0.25, 0.35, 0.30, 0.10],
    "CRAC": [0.10, 0.30, 0.40, 0.20],
    "PDU": [0.05, 0.25, 0.40, 0.30],
    "Server": [0.05, 0.20, 0.45, 0.30],
    "Switch": [0.10, 0.30, 0.40, 0.20],
    "Generator": [0.35, 0.35, 0.20, 0.10],
}

# Median hours by priority (lognormal) before any multipliers
FIRST_RESPONSE_MEDIAN = {"P1": 0.15, "P2": 0.35, "P3": 1.2, "P4": 3.0}
RESOLUTION_MEDIAN = {"P1": 1.5, "P2": 3.0, "P3": 9.0, "P4": 27.0}

# Ticket opening hour weights (0..23): business-hour peaks
HOUR_WEIGHTS = np.array(
    [2, 1.5, 1.2, 1, 1, 1.2, 2, 3, 5, 7, 7.5, 6, 4.5, 5, 6.5, 6.5, 5.5, 4.5, 3.5, 3, 2.8, 2.5, 2.3, 2.1]
)
HOUR_WEIGHTS = HOUR_WEIGHTS / HOUR_WEIGHTS.sum()


def build_technicians() -> pd.DataFrame:
    rows, n = [], 1
    names = rng.permutation([f"{f} {l}" for f in FIRST_NAMES for l in LAST_NAMES])
    for site, shifts in TECH_PLAN.items():
        for shift in shifts:
            hire = YEAR_START - pd.Timedelta(days=int(rng.integers(120, 2400)))
            rows.append(
                {
                    "technician_id": f"T{n:03d}",
                    "name": names[n],
                    "site_id": site,
                    "shift": shift,
                    "hire_date": hire.date(),
                    "termination_date": None,
                }
            )
            n += 1
    techs = pd.DataFrame(rows)
    # One afternoon technician in Rio leaves in August and is not replaced
    rio_afternoon = techs[(techs.site_id == "RJ01") & (techs["shift"] == "afternoon")].index[0]
    techs.loc[rio_afternoon, "termination_date"] = pd.Timestamp("2026-08-14").date()
    return techs


def build_equipment() -> pd.DataFrame:
    rows, n = [], 1
    for site in SITES.site_id:
        for etype, (models, units, _, _) in EQUIPMENT_TYPES.items():
            for _ in range(units):
                rows.append(
                    {
                        "equipment_id": f"EQ{n:04d}",
                        "site_id": site,
                        "equipment_type": etype,
                        "model": rng.choice(models),
                        "install_date": (YEAR_START - pd.Timedelta(days=int(rng.integers(90, 3000)))).date(),
                    }
                )
                n += 1
    return pd.DataFrame(rows)


def build_timesheet(techs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    days = pd.date_range(YEAR_START, YEAR_END.normalize(), freq="D")
    for t in techs.itertuples():
        start_h, end_h = SHIFTS[t.shift]
        offset = int(rng.integers(0, 7))  # each technician has a different pair of days off
        for i, day in enumerate(days):
            if t.termination_date is not None and pd.notna(t.termination_date) and day.date() > t.termination_date:
                break
            if (i + offset) % 7 in (5, 6):  # two days off per week
                continue
            if rng.random() < 0.03:  # occasional absence
                continue
            clock_in = day + pd.Timedelta(hours=start_h) + pd.Timedelta(minutes=int(rng.normal(0, 8)))
            clock_out = day + pd.Timedelta(hours=end_h) + pd.Timedelta(minutes=int(rng.normal(10, 15)))
            rows.append(
                {"technician_id": t.technician_id, "work_date": day.date(), "clock_in": clock_in, "clock_out": clock_out}
            )
    return pd.DataFrame(rows)


def shift_of(ts: pd.Timestamp) -> str:
    h = ts.hour
    if 6 <= h < 14:
        return "morning"
    if 14 <= h < 22:
        return "afternoon"
    return "night"


def shift_date(ts: pd.Timestamp):
    """Night shift that starts at 22:00 belongs to the day it started."""
    return (ts - pd.Timedelta(days=1)).date() if ts.hour < 6 else ts.date()


def build_tickets(equipment: pd.DataFrame, techs: pd.DataFrame, timesheet: pd.DataFrame) -> pd.DataFrame:
    on_duty = timesheet.merge(techs[["technician_id", "site_id", "shift"]], on="technician_id")
    duty_index = on_duty.groupby(["site_id", "work_date", "shift"])["technician_id"].apply(list).to_dict()

    # Failure rate per unit per year, by type; one model is clearly worse
    base_rate = {"UPS": 4, "Chiller": 5, "CRAC": 3, "PDU": 1.2, "Server": 1.5, "Switch": 1.5, "Generator": 3}
    days = (YEAR_END - YEAR_START).days + 1
    month_factor = {m: f for m, f in zip(range(1, 13), [0.9, 0.95, 1.0, 1.0, 0.95, 0.9, 0.9, 1.0, 1.1, 1.15, 1.2, 1.25])}

    events = []
    for eq in equipment.itertuples():
        rate = base_rate[eq.equipment_type] * (2.2 if eq.model == "PowerGuard X200" else 1.0)
        n = rng.poisson(rate)
        for _ in range(n):
            day = YEAR_START + pd.Timedelta(days=int(rng.integers(0, days)))
            if rng.random() > month_factor[day.month] / 1.25:
                day = YEAR_START + pd.Timedelta(days=int(rng.integers(0, days)))
            opened = day + pd.Timedelta(hours=int(rng.choice(24, p=HOUR_WEIGHTS)), minutes=int(rng.integers(0, 60)))
            events.append((eq, opened, False))
            # Faulty model: more repeat failures within 30 days
            repeat_p = 0.30 if eq.model == "PowerGuard X200" else 0.04
            if rng.random() < repeat_p:
                events.append((eq, opened + pd.Timedelta(hours=float(rng.uniform(24, 30 * 24))), True))

    rows = []
    for eq, opened, _ in sorted(events, key=lambda e: e[1]):
        if opened > YEAR_END:
            continue
        etype = eq.equipment_type
        _, _, failures, type_factor = EQUIPMENT_TYPES[etype]
        priority = rng.choice(["P1", "P2", "P3", "P4"], p=PRIORITY_BY_TYPE[etype])
        shift = shift_of(opened)
        available = duty_index.get((eq.site_id, shift_date(opened), shift), [])
        extra_wait = 0.0
        if not available:  # nobody on duty: wait for the next shift
            next_ts = opened + pd.Timedelta(hours=8)
            available = duty_index.get((eq.site_id, shift_date(next_ts), shift_of(next_ts)), [])
            extra_wait = float(rng.uniform(2, 7))
        if not available:
            available = list(techs.loc[techs.site_id == eq.site_id, "technician_id"])
        technician = rng.choice(available)
        team_size = max(len(available), 1)

        site_factor = {"SP01": 1.0, "CP01": 1.05, "RJ01": 1.25}[eq.site_id]
        if eq.site_id == "RJ01" and opened >= pd.Timestamp("2026-08-15"):
            site_factor *= 1.35  # understaffed after the resignation
        night_factor = 1.7 if shift == "night" else 1.0
        load_factor = 1.0 + 0.15 * max(0, 3 - team_size)

        fr_hours = FIRST_RESPONSE_MEDIAN[priority] * np.exp(rng.normal(0, 0.6)) * night_factor * load_factor + extra_wait
        res_hours = (
            RESOLUTION_MEDIAN[priority]
            * np.exp(rng.normal(0, 0.55))
            * type_factor
            * site_factor
            * (1.4 if eq.model == "PowerGuard X200" else 1.0)
            * load_factor
        )
        res_hours = max(res_hours, fr_hours + float(rng.uniform(0.2, 1.5)))
        first_response = opened + pd.Timedelta(hours=fr_hours)
        closed = opened + pd.Timedelta(hours=res_hours)

        rows.append(
            {
                "equipment_id": eq.equipment_id,
                "technician_id": technician,
                "priority": priority,
                "failure_type": rng.choice(failures),
                "opened_at": opened.floor("min"),
                "first_response_at": first_response.floor("min"),
                "closed_at": closed.floor("min") if closed <= YEAR_END else pd.NaT,  # still open at year end
            }
        )

    tickets = pd.DataFrame(rows)
    tickets.insert(0, "ticket_id", [f"INC{n:06d}" for n in range(1, len(tickets) + 1)])
    return inject_quality_issues(tickets)


def inject_quality_issues(tickets: pd.DataFrame) -> pd.DataFrame:
    """Real operational data is never perfectly clean. A few problems are added on purpose."""
    t = tickets.copy()
    idx = rng.choice(t.index[t.closed_at.notna()], size=16, replace=False)
    a, b, c, d = idx[:3], idx[3:7], idx[7:13], idx[13:16]
    t.loc[a, "closed_at"] = t.loc[a, "opened_at"] - pd.to_timedelta(rng.integers(30, 300, 3), unit="min")
    t.loc[b, "first_response_at"] = t.loc[b, "closed_at"] + pd.to_timedelta(rng.integers(10, 120, 4), unit="min")
    t.loc[c, "first_response_at"] = pd.NaT
    t.loc[d, "equipment_id"] = ["EQ9999", "EQ9998", "EQ9999"]
    dupes = t.sample(2, random_state=SEED)
    t = pd.concat([t, dupes]).sort_values("opened_at").reset_index(drop=True)
    t["priority"] = t["priority"].where(rng.random(len(t)) > 0.004, t["priority"].str.lower())
    return t


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="data", help="output folder (default: data)")
    out = Path(parser.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)

    techs = build_technicians()
    equipment = build_equipment()
    timesheet = build_timesheet(techs)
    tickets = build_tickets(equipment, techs, timesheet)

    tables = {
        "sites": SITES,
        "technicians": techs,
        "equipment": equipment,
        "sla_policy": SLA_POLICY,
        "tickets": tickets,
        "timesheet": timesheet,
    }
    for name, df in tables.items():
        df.to_csv(out / f"{name}.csv", index=False)
        print(f"{name:<12} {len(df):>6} rows -> {out / (name + '.csv')}")


if __name__ == "__main__":
    main()
