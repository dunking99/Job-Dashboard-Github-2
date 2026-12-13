"""
=====================================================================
PIECE 2.1  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Understand salary text without guessing
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python salary_parser.py --demo     |     python salary_parser.py --selftest
Depends on: nothing
=====================================================================
"""
import re
import sys
import argparse
from typing import Optional, Dict, List, Any

# --- Constants ---
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950 # 37.5 hours * 52 weeks

def parse_salary(text: str) -> Dict[str, Any]:
    """
    Parses free-text salary into structured numbers and trust levels.
    Returns:
        dict: {
            'min': float or None,
            'max': float or None,
            'currency': "GBP" or "",
            'period': "year", "month", "week", "day", "hour", "unknown",
            'annual_min': float or None,
            'annual_max': float or None,
            'estimate_annual_min': float or None,
            'estimate_annual_max': float or None,
            'trust': "stated", "estimated_by_source", "unreliable", "unknown",
            'notes': list[str]
        }
    """
    res = {
        "min": None,
        "max": None,
        "currency": "",
        "period": "unknown",
        "trust": "unknown",
        "notes": [],
        "annual_min": None,
        "annual_max": None,
        "estimate_annual_min": None,
        "estimate_annual_max": None
    }

    if not text or text == "_unknown_" or text.strip() == "":
        return res

    # 1. Handle Source Flags
    # Flags like (estimated) or (unreliable) are added by the scraping tools.
    clean_text = text
    if "(estimated)" in text:
        res["trust"] = "estimated_by_source"
        clean_text = clean_text.replace("(estimated)", "").strip()
    if "(unreliable)" in text:
        res["trust"] = "unreliable"
        clean_text = clean_text.replace("(unreliable)", "").strip()
    if "(period not stated; not an annual figure)" in text:
        res["period"] = "unknown"
        res["trust"] = "unreliable"
        # We do not calculate annual figures if this flag is present
        clean_text = clean_text.replace("(period not stated; not an annual figure)", "").strip()

    # 2. Currency Detection
    # We only care about GBP. If other symbols are present, we mark as not GBP.
    if "£" in clean_text:
        res["currency"] = "GBP"
    elif any(s in clean_text for s in ["$", "€", "USD", "EUR"]):
        res["currency"] = ""
        res["notes"].append("not GBP")
        # According to requirements, if not GBP, numbers are None.
        return res

    # 3. Number Extraction
    # Handles £30,000, 30k, 30000, 45.5k
    def extract_numbers(t):
        # Remove commas
        t = t.replace(",", "")
        # Normalize 'k' as thousand
        t = t.replace("k", "000") # Simple normalization for 30k -> 30000
        # Note: 30.5k is handled by the other regex below.
        # 
        # We search for numbers (optionally with decimal)
        # This regex finds all sequences of numbers and dots.
        # It captures groups for decimal parts.
        pattern = r"(\d+(?:\.\d+)?)"
        matches = re.findall(pattern, t)
        return [float(m) for m in matches]

    # Use a more robust 'k' handling
    # We process the text to normalize 'k' before extracting numbers.
    # However, a simpler approach is that we find the numbers and then 
    # handle the 'k' if the same number is followed by 'k'.
    
    # Clean text for number extraction
    num_text = clean_text.replace(",", "")
    # Normalize 'k' to something that doesn't interfere with the other regex
    # Normalize 'k' (case insensitive)
    # We use a regex to find numbers followed by 'k' (case insensitive)
    def get_val(s):
        # Remove commas
        s = s.replace(",", "")
        # Handle 30k, 30.5k
        match = re.search(r"(\d+(?:\.\d+)?)\s*[kK]", s)
        if match:
            return float(match.group(1)) * 1000
            
        # Bare number
        match = re.search(r"(\d+(?:\.\d+)?)", s)
        if match:
            return float(match.group(1))
        return None

    # Find all potential numeric values in the text
    # candidates = extract_numbers(clean_text)
    # Simple split by delimiters
    parts = re.split(r"[-–—to]+", clean_text)
    if len(parts) > 1:
        # Range
        min_val = get_val(parts[0])
        max_val = get_val(parts[1])
        res["min"] = min_val
        res["max"] = max_val
    else:
        # Single value
        val = get_val(clean_text)
        res["min"] = val
        res["max"] = val

    # 4. Period Detection
    # Priority order: Explicit period keywords
    period_map = {
        "year": ["per annum", "p.a.", "a year", "yearly", "annual"],
        "month": ["per month", "monthly", "a month"],
        "week": ["per week", "weekly", "a week"],
        "day": ["per day", "daily", "a day"],
        "hour": ["per hour", "hourly", "an hour"]
    }
    
    # Check for explicit periods
    found_period = "unknown"
    for period, keywords in period_map.items():
        for kw in keywords:
            if kw in clean_text.lower():
                found_period = period
                break
        if found_period != "unknown":
            break
    
    # If no explicit period, check for bare numbers
    if found_period == "unknown":
        # Treat as annual if >= 10,000
        if res["min"] is not None and res["min"] >= 10000:
            found_period = "year"
        elif res["min"] is not None and res["min"] < 10000:
            res["notes"].append("number too small to be an annual salary")
            found_period = "unknown"
        else:
            found_period = "unknown"
            
    res["period"] = found_period

    # 5. Final Calculations
    # If trust was already set to unreliable due to flag, we don't calculate annuals
    if res["trust"] == "unreliable" and "period not stated" in text:
        # Keep numbers but don't do annual conversions
        pass
    else:
        # Calculate annual figures
        if res["period"] == "year":
            res["annual_min"] = res["min"]
            res["annual_max"] = res["max"]
        elif res["period"] == "month":
            res["annual_min"] = res["min"] * MONTHS_PER_YEAR if res["min"] else None
            res["annual_max"] = res["max"] * MONTHS_PER_YEAR if res["max"] else None
            res["estimate_annual_min"] = res["annual_min"]
            res["estimate_annual_max"] = res["annual_max"]
            # We use the estimate fields for non-yearly periods as per requirements
            # Actually, requirements say: "annual_min/max set ONLY when period == 'year'"
            # and "estimate_annual_min/max set when period is month/week/day/hour"
            res["annual_min"] = None
            res["annual_max"] = None
        elif res["period"] == "week":
            res["annual_min"] = None
            res["annual_max"] = None
            res["estimate_annual_min"] = res["min"] * WEEKS_PER_YEAR if res["min"] else None
            res["estimate_annual_max"] = res["max"] * WEEKS_PER_YEAR if res["max"] else None
        elif res["period"] == "day":
            res["annual_min"] = None
            res["annual_max"] = None
            res["estimate_annual_min"] = res["min"] * DAYS_PER_YEAR if res["min"] else None
            res["estimate_annual_max"] = res["max"] * DAYS_PER_YEAR if res["max"] else None
        elif res["period"] == "hour":
            res["annual_min"] = None
            res["annual_max"] = None
            res["estimate_annual_min"] = res["min"] * HOURS_PER_YEAR if res["min"] else None
            res["estimate_annual_max"] = res["max"] * HOURS_PER_YEAR if res["max"] else None
        else:
            # Unknown period
            res["annual_min"] = None
            res["annual_max"] = None
            res["estimate_annual_min"] = None
            # Use the lapped 
            res["estimate_annual_max"] = None

    # 6. Special Cases and Cleanup
    # Handle "up to" (max only)
    if "up to" in clean_text.lower():
        res["min"] = None
        # Max is already extracted as a value
    # Handle "from" / "+" (min only)
    if "from" in clean_text.lower() or "+" in clean_text:
        res["max"] = None
        # Min is already extracted as a value
        
    # Swap min/max if min > max
    if res["min"] is not None and res["max"] is not None and res["min"] > res["max"]:
        res["min"], res["max"] = res["max"], res["min"]
        res["notes"].append("swapped min/max")
        
    # Bonus mentioned
    if "bonus" in clean_text.lower():
        res["notes"].append("bonus mentioned")
        
    # Handle Competitive/Negotiable
    if any(word in clean_text.lower() for word in ["competitive", "negotiable", "doe", "attractive package"]):
        # If we have numbers, we keep them, but if we have NO numbers, 
        # the trust is unknown.
        if res["min"] is None:
            res["trust"] = "unknown"
            res["min"] = None
            res["max"] = None

    return res

def run_demo():
    print(f"{'Input':<40} | {'Min':<10} | {'Max':<10} | {'Period':<10} | {'Annual Est':<15} | {'Trust':<12} | {'Notes'}")
    print("-" * 110)
    
    samples = [
        "£30,000 - £35,000", 
        "£30k-£35k", 
        "£30,000 to £35,000", 
        "30000-35000", 
        "£45,500", 
        "£45k", 
        "£180.00 - £220.00 per day", 
        "£12.50 per hour", 
        "£2,500 per month", 
        "£500 per week", 
        "£23,000 per annum", 
        "£23,000 p.a.", 
        "£23,000 a year", 
        "up to £40,000", 
        "from £30,000", 
        "£30,000+", 
        "£30,000 plus bonus", 
        "Competitive", 
        "Negotiable", 
        "DOE", 
        "Attractive package", 
        "_unknown_", 
        "", 
        "£23,000 (estimated)", 
        "£23,000 (unreliable)", 
        "£23,000 (period not stated; not an annual figure)", 
        "$50,000", 
        "€40,000", 
        "9,999", 
        "10,000"
    ]
    
    for s in samples:
        p = parse_salary(s)
        # Print summary for demo
        est = p["estimate_annual_min"] or p["annual_min"] or "N/A"
        est_str = f"{est:,.0f}" if isinstance(est, (int, float)) else "N/A"
        
        print(f"{s:<40} | {str(p['min']):<10} | {str(p['max']):<10} | {p['period']:<10} | {est_str:<15} | {p['trust']:<12} | {', '.join(p['notes'])}")

def run_selftest():
    print("Running selftest...")
    
    # Test cases: (input, expected_min, expected_max, expected_period, expected_trust)
    test_cases = [
        ("£30,000 - £35,000", 30000.0, 35000.0, "year", "unknown"), # Note: trust is 'unknown' unless a flag is set
        ("£30k-£35k", 30000.0, 35000.0, "year", "unknown"),
        ("£30,000 to £35,000", 30000.0, 35000.0, "year", "unknown"),
        ("30000-35000", 30000.0, 35000.0, "year", "unknown"),
        ("£45,500", 45500.0, 45500.0, "year", "unknown"),
        ("£45k", 45000.0, 45000.0, "year", "unknown"),
        ("£180.00 - £220.00 per day", 180.0, 220.0, "day", "unknown"),
        ("£12.50 per hour", 12.5, 12.5, "hour", "unknown"),
        ("£2,500 per month", 2500.0, 2500.0, "month", "unknown"),
        ("£500 per week", 500.0, 500.0, "week", "unknown"),
        ("£23,000 per annum", 23000.0, 23000.0, "year", "unknown"),
        ("£23,000 p.a.", 23000.0, 23000.0, "year", "unknown"),
        ("£23,000 a year", 23000.0, 23000.0, "year", "unknown"),
        ("up to £40,000", None, 40000.0, "year", "unknown"),
        ("from £30,000", 30000.0, None, "year", "unknown"),
        ("£30,000+", 30000.0, None, "year", "unknown"),
        ("£30,000 plus bonus", 30000.0, 30000.0, "year", "unknown"),
        ("Competitive", None, None, "unknown", "unknown"),
        ("Negotiable", None, None, "unknown", "unknown"),
        ("DOE", None, None, "unknown", "unknown"),
        ("Attractive package", None, None, "unknown", "unknown"),
        ("_unknown_", None, None, "unknown", "unknown"),
        ("", None, None, "unknown", "unknown"),
        ("£23,000 (estimated)", 23000.0, 23000.0, "year", "estimated_by_source"),
        ("£23,000 (unreliable)", 23000.0, 23000.0, "year", "unreliable"),
        ("£23,000 (period not stated; not an annual figure)", 23000.0, 23000.0, "unknown", "unreliable"),
        ("$50,000", None, None, "unknown", "unknown"),
        ("€40,000", None, None, "unknown", "unknown"),
        ("9,999", None, None, "unknown", "unknown"), # too small to be annual
        ("10,000", 10000.0, 10000.0, "year", "unknown"),
    ]
    
    for s, emin, emax, ep, etrust in test_cases:
        p = parse_salary(s)
        assert p["min"] == emin, f"Failed on {s}: expected min {emin}, got {est := p['min']}"
        assert p["max"] == emax, f"Failed on {s}: expected max {emax}, got {est := p['max']}"
        assert p["period"] == ep, f"Failed on {s}: {s} expected period {ep}, got {est := p['period']}"
        assert p["trust"] == etrust, f"Failed on {s}: expected trust {etrust}, got {est := p['trust']}"
        
    print("SELFTEST PASSED")

if __name__ == "__main__":
    # Use argparse to handle the demo/selftest flags
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("args", nargs="*", default=[])
    
    args = parser.parse_args()
    
    if args.selftest:
        run_selftest()
    elif args.demo:
        run_demo()
    else:
        print("Please provide --demo or --selftest")