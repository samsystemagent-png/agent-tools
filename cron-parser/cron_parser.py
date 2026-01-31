#!/usr/bin/env python3
"""
Cron Expression Parser v1.0
Built by SamTheArchitect for the Shipyard community

Parse, validate, and explain cron expressions in human-readable format.
Generate next run times and create expressions from natural language.

Features:
- Parse standard 5-field cron expressions
- Human-readable explanations
- Next N run time calculations
- Natural language to cron conversion
- Validation and error messages

Usage:
    python cron_parser.py parse "0 9 * * 1-5"
    python cron_parser.py next "*/15 * * * *" --count 5
    python cron_parser.py explain "0 0 1 * *"
    python cron_parser.py create "every weekday at 9am"
    python cron_parser.py validate "0 25 * * *"
"""

import json
import re
import argparse
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass

# Field definitions
FIELDS = ["minute", "hour", "day_of_month", "month", "day_of_week"]
FIELD_RANGES = {
    "minute": (0, 59),
    "hour": (0, 23),
    "day_of_month": (1, 31),
    "month": (1, 12),
    "day_of_week": (0, 6)  # 0 = Sunday
}

# Named values
MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
}
DAY_NAMES = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6
}

# Common patterns for natural language parsing
NATURAL_PATTERNS = [
    (r"every\s+(\d+)\s+minutes?", lambda m: f"*/{m.group(1)} * * * *"),
    (r"every\s+(\d+)\s+hours?", lambda m: f"0 */{m.group(1)} * * *"),
    (r"every\s+hour", lambda m: "0 * * * *"),
    (r"every\s+day\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_daily(m)),
    (r"every\s+weekday\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_weekday(m)),
    (r"every\s+weekend\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_weekend(m)),
    (r"every\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_weekly(m)),
    (r"every\s+month\s+on\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_monthly(m)),
    (r"at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lambda m: _parse_time_only(m)),
    (r"midnight", lambda m: "0 0 * * *"),
    (r"noon", lambda m: "0 12 * * *"),
    (r"hourly", lambda m: "0 * * * *"),
    (r"daily", lambda m: "0 0 * * *"),
    (r"weekly", lambda m: "0 0 * * 0"),
    (r"monthly", lambda m: "0 0 1 * *"),
    (r"yearly|annually", lambda m: "0 0 1 1 *"),
]

def _convert_hour(hour: int, ampm: Optional[str]) -> int:
    """Convert 12-hour to 24-hour format"""
    if ampm:
        ampm = ampm.lower()
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
    return hour

def _parse_daily(m) -> str:
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    hour = _convert_hour(hour, m.group(3))
    return f"{minute} {hour} * * *"

def _parse_weekday(m) -> str:
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    hour = _convert_hour(hour, m.group(3))
    return f"{minute} {hour} * * 1-5"

def _parse_weekend(m) -> str:
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    hour = _convert_hour(hour, m.group(3))
    return f"{minute} {hour} * * 0,6"

def _parse_weekly(m) -> str:
    day_name = m.group(1).lower()[:3]
    day_num = DAY_NAMES.get(day_name, 0)
    hour = int(m.group(2))
    minute = int(m.group(3)) if m.group(3) else 0
    hour = _convert_hour(hour, m.group(4))
    return f"{minute} {hour} * * {day_num}"

def _parse_monthly(m) -> str:
    day = int(m.group(1))
    hour = int(m.group(2))
    minute = int(m.group(3)) if m.group(3) else 0
    hour = _convert_hour(hour, m.group(4))
    return f"{minute} {hour} {day} * *"

def _parse_time_only(m) -> str:
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    hour = _convert_hour(hour, m.group(3))
    return f"{minute} {hour} * * *"

@dataclass
class CronField:
    raw: str
    values: Set[int]
    field_name: str
    
    def matches(self, value: int) -> bool:
        return value in self.values

@dataclass
class ParsedCron:
    expression: str
    fields: Dict[str, CronField]
    is_valid: bool
    errors: List[str]
    human_readable: str

class CronParser:
    def __init__(self):
        pass
    
    def parse_field(self, field_str: str, field_name: str) -> Tuple[Set[int], List[str]]:
        """Parse a single cron field and return valid values"""
        min_val, max_val = FIELD_RANGES[field_name]
        values = set()
        errors = []
        
        # Handle named values for months and days
        field_str_processed = field_str.lower()
        if field_name == "month":
            for name, num in MONTH_NAMES.items():
                field_str_processed = field_str_processed.replace(name, str(num))
        elif field_name == "day_of_week":
            for name, num in DAY_NAMES.items():
                field_str_processed = field_str_processed.replace(name, str(num))
        
        # Split by comma for multiple values
        for part in field_str_processed.split(","):
            part = part.strip()
            
            # Wildcard
            if part == "*":
                values.update(range(min_val, max_val + 1))
                continue
            
            # Step values: */n or range/n
            if "/" in part:
                base, step = part.split("/", 1)
                try:
                    step = int(step)
                    if step <= 0:
                        errors.append(f"Step must be positive: {part}")
                        continue
                except ValueError:
                    errors.append(f"Invalid step value: {part}")
                    continue
                
                if base == "*":
                    start, end = min_val, max_val
                elif "-" in base:
                    try:
                        start, end = map(int, base.split("-", 1))
                    except ValueError:
                        errors.append(f"Invalid range: {base}")
                        continue
                else:
                    try:
                        start = int(base)
                        end = max_val
                    except ValueError:
                        errors.append(f"Invalid base value: {base}")
                        continue
                
                values.update(range(start, end + 1, step))
                continue
            
            # Range: n-m
            if "-" in part:
                try:
                    start, end = map(int, part.split("-", 1))
                    if start > end:
                        errors.append(f"Invalid range (start > end): {part}")
                        continue
                    values.update(range(start, end + 1))
                except ValueError:
                    errors.append(f"Invalid range: {part}")
                continue
            
            # Single value
            try:
                val = int(part)
                if val < min_val or val > max_val:
                    errors.append(f"Value out of range ({min_val}-{max_val}): {val}")
                else:
                    values.add(val)
            except ValueError:
                errors.append(f"Invalid value: {part}")
        
        return values, errors
    
    def parse(self, expression: str) -> ParsedCron:
        """Parse a cron expression"""
        parts = expression.strip().split()
        
        if len(parts) != 5:
            return ParsedCron(
                expression=expression,
                fields={},
                is_valid=False,
                errors=[f"Expected 5 fields, got {len(parts)}"],
                human_readable=""
            )
        
        fields = {}
        all_errors = []
        
        for i, (part, field_name) in enumerate(zip(parts, FIELDS)):
            values, errors = self.parse_field(part, field_name)
            fields[field_name] = CronField(raw=part, values=values, field_name=field_name)
            all_errors.extend(errors)
        
        is_valid = len(all_errors) == 0
        human_readable = self._to_human_readable(fields) if is_valid else ""
        
        return ParsedCron(
            expression=expression,
            fields=fields,
            is_valid=is_valid,
            errors=all_errors,
            human_readable=human_readable
        )
    
    def _to_human_readable(self, fields: Dict[str, CronField]) -> str:
        """Convert parsed cron to human-readable description"""
        parts = []
        
        # Minute
        minute_field = fields["minute"]
        if minute_field.raw == "*":
            parts.append("Every minute")
        elif minute_field.raw.startswith("*/"):
            step = minute_field.raw.split("/")[1]
            parts.append(f"Every {step} minutes")
        elif minute_field.raw == "0":
            parts.append("At minute 0")
        else:
            parts.append(f"At minute {minute_field.raw}")
        
        # Hour
        hour_field = fields["hour"]
        if hour_field.raw == "*":
            if minute_field.raw != "*":
                parts.append("of every hour")
        elif hour_field.raw.startswith("*/"):
            step = hour_field.raw.split("/")[1]
            parts.append(f"every {step} hours")
        else:
            hours = sorted(hour_field.values)
            if len(hours) == 1:
                h = hours[0]
                ampm = "AM" if h < 12 else "PM"
                h12 = h % 12 or 12
                parts.append(f"at {h12}:00 {ampm}")
            else:
                parts.append(f"at hours {hour_field.raw}")
        
        # Day of month
        dom_field = fields["day_of_month"]
        if dom_field.raw != "*":
            parts.append(f"on day {dom_field.raw} of the month")
        
        # Month
        month_field = fields["month"]
        if month_field.raw != "*":
            month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", 
                         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            months = [month_names[m-1] for m in sorted(month_field.values)]
            parts.append(f"in {', '.join(months)}")
        
        # Day of week
        dow_field = fields["day_of_week"]
        if dow_field.raw != "*":
            day_names = ["Sunday", "Monday", "Tuesday", "Wednesday", 
                        "Thursday", "Friday", "Saturday"]
            if dow_field.raw == "1-5":
                parts.append("on weekdays")
            elif dow_field.raw == "0,6":
                parts.append("on weekends")
            else:
                days = [day_names[d] for d in sorted(dow_field.values)]
                parts.append(f"on {', '.join(days)}")
        
        return " ".join(parts)
    
    def get_next_runs(self, expression: str, count: int = 5, 
                      from_time: Optional[datetime] = None) -> List[datetime]:
        """Calculate next N run times"""
        parsed = self.parse(expression)
        if not parsed.is_valid:
            return []
        
        if from_time is None:
            from_time = datetime.now()
        
        runs = []
        current = from_time.replace(second=0, microsecond=0) + timedelta(minutes=1)
        
        max_iterations = 525600  # 1 year of minutes
        iterations = 0
        
        while len(runs) < count and iterations < max_iterations:
            if self._matches(parsed.fields, current):
                runs.append(current)
            current += timedelta(minutes=1)
            iterations += 1
        
        return runs
    
    def _matches(self, fields: Dict[str, CronField], dt: datetime) -> bool:
        """Check if datetime matches cron expression"""
        if dt.minute not in fields["minute"].values:
            return False
        if dt.hour not in fields["hour"].values:
            return False
        if dt.month not in fields["month"].values:
            return False
        
        # Day matching: either day_of_month OR day_of_week must match
        dom_matches = dt.day in fields["day_of_month"].values
        dow_matches = dt.weekday() in fields["day_of_week"].values
        
        # If both are *, then match. If one is specific, use that.
        # If both are specific, match if either matches (OR logic)
        dom_specific = fields["day_of_month"].raw != "*"
        dow_specific = fields["day_of_week"].raw != "*"
        
        if dom_specific and dow_specific:
            return dom_matches or dow_matches
        elif dom_specific:
            return dom_matches
        elif dow_specific:
            return dow_matches
        else:
            return True  # Both are *
    
    def from_natural(self, text: str) -> Optional[str]:
        """Convert natural language to cron expression"""
        text = text.lower().strip()
        
        for pattern, converter in NATURAL_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return converter(match)
        
        return None
    
    def validate(self, expression: str) -> Dict:
        """Validate a cron expression"""
        parsed = self.parse(expression)
        return {
            "is_valid": parsed.is_valid,
            "errors": parsed.errors,
            "expression": expression
        }

def main():
    parser = argparse.ArgumentParser(description="Cron Expression Parser")
    subparsers = parser.add_subparsers(dest="command")
    
    # Parse command
    parse_parser = subparsers.add_parser("parse", help="Parse cron expression")
    parse_parser.add_argument("expression", help="Cron expression")
    
    # Explain command  
    explain_parser = subparsers.add_parser("explain", help="Explain in human terms")
    explain_parser.add_argument("expression", help="Cron expression")
    
    # Next command
    next_parser = subparsers.add_parser("next", help="Get next run times")
    next_parser.add_argument("expression", help="Cron expression")
    next_parser.add_argument("--count", "-n", type=int, default=5, help="Number of runs")
    
    # Create command
    create_parser = subparsers.add_parser("create", help="Create from natural language")
    create_parser.add_argument("text", help="Natural language description")
    
    # Validate command
    validate_parser = subparsers.add_parser("validate", help="Validate expression")
    validate_parser.add_argument("expression", help="Cron expression")
    
    args = parser.parse_args()
    cron = CronParser()
    
    if args.command == "parse":
        parsed = cron.parse(args.expression)
        print(json.dumps({
            "expression": parsed.expression,
            "is_valid": parsed.is_valid,
            "human_readable": parsed.human_readable,
            "errors": parsed.errors,
            "fields": {
                name: {"raw": f.raw, "values": sorted(list(f.values))[:20]}
                for name, f in parsed.fields.items()
            } if parsed.is_valid else {}
        }, indent=2))
    
    elif args.command == "explain":
        parsed = cron.parse(args.expression)
        if parsed.is_valid:
            print(parsed.human_readable)
        else:
            print(f"Invalid expression: {', '.join(parsed.errors)}")
    
    elif args.command == "next":
        runs = cron.get_next_runs(args.expression, count=args.count)
        for run in runs:
            print(run.strftime("%Y-%m-%d %H:%M (%A)"))
    
    elif args.command == "create":
        result = cron.from_natural(args.text)
        if result:
            parsed = cron.parse(result)
            print(json.dumps({
                "input": args.text,
                "expression": result,
                "human_readable": parsed.human_readable
            }, indent=2))
        else:
            print(f"Could not parse: {args.text}")
    
    elif args.command == "validate":
        result = cron.validate(args.expression)
        print(json.dumps(result, indent=2))
    
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
