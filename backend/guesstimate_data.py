"""
Y-Knot Guesstimate Problem Bank & Anchor Data Vault
---------------------------------------------------
Grounded in `guesstimate-cheatsheet.html`, `playbook.html`, and historic B-school
GDPI / Consulting interview cases.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Ground-truth India Anchor Numbers matching Y-Knot's Guesstimate Data Vault
ANCHOR_FACTS: Dict[str, Any] = {
    "demographics": {
        "india_population": "1.45 Billion (145 Crore)",
        "gender_split_women_men": "48% / 52%",
        "urban_rural_split": "35% Urban / 65% Rural",
        "avg_household_size": "4 to 5 people (~32 Crore households)",
        "life_expectancy": "70.4 years",
        "age_distribution": {
            "0-14": "26%",
            "15-24": "18%",
            "25-34": "17%",
            "35-44": "14%",
            "45-54": "10%",
            "55+": "15%",
        },
    },
    "major_cities_population_millions": {
        "Delhi NCR": 32.9,
        "Mumbai": 21.3,
        "Kolkata": 15.3,
        "Bangalore": 13.6,
        "Chennai": 11.8,
        "Hyderabad": 10.8,
        "Ahmedabad": 8.7,
        "Surat": 8.1,
    },
    "income_distribution_india": {
        "upper_gt_20L": "2%",
        "upper_middle": "10%",
        "middle": "40%",
        "lower_middle": "38%",
        "lower": "10%",
    },
    "digital_and_assets": {
        "india_gdp": "~$4.1 Trillion (Services 55%, Industry 28%, Agriculture 17%)",
        "smartphone_users": "750M+ (~71% of 15+ population)",
        "active_internet_users": "850M+ (~50-58% overall)",
        "5g_users": "150M+",
        "ecommerce_annual_shoppers": "200M",
        "car_ownership_households": "8%",
        "two_wheeler_ownership_households": "50%",
        "ac_penetration_households": "5-7%",
    },
}

GUESSTIMATE_PROBLEMS: List[Dict[str, Any]] = [
    {
        "id": "starbucks-mumbai-rev",
        "title": "Estimate the daily revenue of a busy Starbucks outlet in Mumbai.",
        "category": "Revenue Estimation",
        "difficulty": "Easy",
        "approach_hint": "Bottom-Up (Capacity / Footfall × AOV)",
        "benchmark_range": "₹85,000 – ₹1,40,000 per day",
        "benchmark_low": 85000,
        "benchmark_high": 140000,
        "unit": "INR/day",
        "expected_dimensions": [
            "Operating hours split into Peak vs Off-Peak (e.g. 15 hrs: 6 peak, 9 off-peak)",
            "Billing counter velocity OR seating capacity + table turnover",
            "Takeaway / delivery share vs dine-in",
            "Average Order Value (beverage + food attach rate, ~₹350–₹450)",
        ],
        "common_pitfalls": [
            "Forgetting food/merchandise attach rate or delivery orders (Zomato/Swiggy)",
            "Assuming 100% occupancy across all 15 hours instead of peak/off-peak split",
        ],
    },
    {
        "id": "premium-smartphones-india",
        "title": "Estimate the annual market (units sold) for premium smartphones (priced >₹50,000) in India.",
        "category": "Market Sizing",
        "difficulty": "Easy",
        "approach_hint": "Top-Down (Population Funnel + Replacement Cycle)",
        "benchmark_range": "1.2 Crore – 2.5 Crore units/year (12M–25M)",
        "benchmark_low": 12000000,
        "benchmark_high": 25000000,
        "unit": "units/year",
        "expected_dimensions": [
            "India population (1.45B) -> Urban / Upper & Upper-Middle income filter (2%–12%)",
            "Relevant age bracket (15–54 yrs, ~60%)",
            "Preference for premium (>₹50k) vs mid-range + EMI financing uplift",
            "Replacement cycle (every 2.5–3.5 years -> divide stock by cycle)",
        ],
        "common_pitfalls": [
            "Confusing total installed base (stock) with annual sales (flow — forgetting replacement cycle)",
            "Unit error between Crore (10M) and Million (1M)",
        ],
    },
    {
        "id": "ev-scooters-bangalore",
        "title": "Estimate the annual unit sales of electric two-wheelers in Bangalore.",
        "category": "Market Sizing",
        "difficulty": "Medium",
        "approach_hint": "Top-Down (City Households -> 2W Ownership -> Replacement + New -> EV Share)",
        "benchmark_range": "75,000 – 1,50,000 units/year",
        "benchmark_low": 75000,
        "benchmark_high": 150000,
        "unit": "units/year",
        "expected_dimensions": [
            "Bangalore population (~13.6M) -> Households (~3.4M)",
            "Two-wheeler penetration in Bangalore (higher than national 50%, ~65–70%)",
            "Annual purchase rate (replacement cycle ~6–8 years + new buyers + delivery fleet/B2B)",
            "EV share of new 2W sales in Bangalore (~15%–25%, higher than national average)",
        ],
        "common_pitfalls": [
            "Ignoring commercial / quick-commerce delivery fleets (Swiggy/Zepto/Bounce)",
            "Applying EV penetration to total existing 2W stock instead of annual new sales",
        ],
    },
    {
        "id": "zomato-orders-delhi",
        "title": "Estimate the number of food delivery orders placed daily in Delhi NCR.",
        "category": "Market Sizing",
        "difficulty": "Medium",
        "approach_hint": "Top-Down (Delhi Pop -> Income & Age -> Active Users -> Order Frequency)",
        "benchmark_range": "6,00,000 – 12,00,000 orders/day",
        "benchmark_low": 600000,
        "benchmark_high": 1200000,
        "unit": "orders/day",
        "expected_dimensions": [
            "Delhi NCR population (~33M) -> Relevant age group (18–50, ~55%)",
            "Affordability / smartphone & urban digital-savvy filter",
            "Segmentation by Heavy (bachelors/working pros), Medium (families), Light users",
            "Average orders per week/month converted to daily rate",
        ],
        "common_pitfalls": [
            "Treating all users as having the same order frequency instead of segmenting bachelors vs families",
            "Forgetting household-level ordering (1 order often feeds 2–3 people)",
        ],
    },
    {
        "id": "flights-igi-delhi",
        "title": "Estimate the number of flights taking off from Delhi Airport (IGI) in a single day.",
        "category": "Operations & Capacity",
        "difficulty": "Medium",
        "approach_hint": "Bottom-Up (Runway Supply Bottleneck)",
        "benchmark_range": "600 – 800 takeoffs/day (1,200–1,600 total movements)",
        "benchmark_low": 600,
        "benchmark_high": 800,
        "unit": "takeoffs/day",
        "expected_dimensions": [
            "Number of operational runways at IGI Delhi (4 runways, ~3–4 active simultaneously)",
            "Split between takeoffs and landings (roughly 50/50 over 24 hours)",
            "Peak hours vs Off-Peak hours vs Night maintenance/lull utilization",
            "Time interval between consecutive takeoffs/landings (~1.5–2 minutes per active runway)",
        ],
        "common_pitfalls": [
            "Confusing total flight movements (takeoffs + landings) with takeoffs only",
            "Assuming 100% peak runway capacity for all 24 hours",
        ],
    },
    {
        "id": "petrol-pumps-mumbai",
        "title": "Estimate the number of petrol pumps (fuel stations) in Mumbai.",
        "category": "Operations & Capacity",
        "difficulty": "Medium",
        "approach_hint": "Bottom-Up (Vehicle Demand / Pump Throughput) OR Area Density",
        "benchmark_range": "220 – 350 petrol pumps",
        "benchmark_low": 220,
        "benchmark_high": 350,
        "unit": "stations",
        "expected_dimensions": [
            "Demand side: Mumbai 2W + 4W + commercial vehicles × refuels/week",
            "Supply side: Avg dispensers per station (6–8) × avg fueling time (3–5 mins) × utilization",
            "Sanity check via Mumbai area (~600 km²) -> roughly 1 station every 2–2.5 km²",
        ],
        "common_pitfalls": [
            "Ignoring taxis, autos, buses (CNG vs petrol/diesel split)",
            "Skipping an area-density sanity check against Mumbai's ~600 km² footprint",
        ],
    },
    {
        "id": "tea-cups-india-daily",
        "title": "Estimate the number of cups of tea (chai) consumed in India every day.",
        "category": "Market Sizing",
        "difficulty": "Easy",
        "approach_hint": "Top-Down (Population -> Tea Drinkers -> Frequency by Segment)",
        "benchmark_range": "120 Crore – 220 Crore cups/day (1.2B–2.2B)",
        "benchmark_low": 1200000000,
        "benchmark_high": 2200000000,
        "unit": "cups/day",
        "expected_dimensions": [
            "India population (1.45B) -> Age filter (exclude children 0–14 = 26%, leaving ~1.07B)",
            "Tea-drinking penetration (~75–85%, accounting for coffee preference in South India & non-drinkers)",
            "Frequency segmentation: Heavy (3+ cups), Regular (2 cups), Occasional (0.5–1 cup)",
        ],
        "common_pitfalls": [
            "Forgetting to exclude children (0–14 years, 26% of India)",
            "Not accounting for South India coffee drinkers or non-tea drinkers",
        ],
    },
    {
        "id": "red-light-bulbs-delhi",
        "title": "Estimate the number of red traffic light bulbs currently installed in Delhi.",
        "category": "Unconventional / Classic",
        "difficulty": "Hard",
        "approach_hint": "Clarification + Area Grid / Road Intersections",
        "benchmark_range": "12,000 – 30,000 red traffic lights",
        "benchmark_low": 12000,
        "benchmark_high": 30000,
        "unit": "bulbs/units",
        "expected_dimensions": [
            "Clarifying scope: Traffic signals only vs also vehicle tail-lights / decorative bulbs",
            "Delhi area (~1,500 km²) -> Urbanized road network % (~60–70%)",
            "Average density of signalized intersections per km² (major vs minor roads)",
            "Signal heads per intersection (4 directions × 1–2 faces + pedestrian signals)",
        ],
        "common_pitfalls": [
            "Jumping into math without clarifying whether 'red light bulbs' means traffic signals, vehicle brake lights, or residential bulbs",
            "Forgetting there are multiple signal poles/faces per 4-way junction",
        ],
    },
    {
        "id": "cinema-revenue-pvr",
        "title": "Estimate the weekend (Sat + Sun) revenue of a 6-screen multiplex in a Tier-1 mall.",
        "category": "Revenue Estimation",
        "difficulty": "Easy",
        "approach_hint": "Bottom-Up (Seats × Shows × Occupancy × Ticket + F&B + Ads)",
        "benchmark_range": "₹18 Lakhs – ₹35 Lakhs per weekend",
        "benchmark_low": 1800000,
        "benchmark_high": 3500000,
        "unit": "INR/weekend",
        "expected_dimensions": [
            "6 screens × avg seating capacity (~180–220 seats/screen)",
            "Shows per screen per day (~4–5 shows) × 2 weekend days",
            "Occupancy split: Morning (~40–50%) vs Afternoon/Evening (~75–90%)",
            "Revenue streams: Ticket price (~₹300–₹400) + F&B attach rate (~30–40% of ticket rev) + Ad revenue (~10%)",
        ],
        "common_pitfalls": [
            "Counting only ticket sales and missing F&B (popcorn/drinks) and cinema advertising",
            "Forgetting to multiply by 2 days for a weekend (Sat + Sun)",
        ],
    },
    {
        "id": "ac-market-india",
        "title": "Estimate the annual revenue of the residential Air Conditioner (AC) market in India.",
        "category": "Market Sizing",
        "difficulty": "Medium",
        "approach_hint": "Top-Down (Households -> Income/AC Penetration -> Replacement + New Adoption × ASP)",
        "benchmark_range": "₹35,000 Crore – ₹55,000 Crore/year (10M–14M units)",
        "benchmark_low": 350000000000,
        "benchmark_high": 550000000000,
        "unit": "INR/year",
        "expected_dimensions": [
            "India households (~32 Cr) × current AC penetration (5–7% = ~2 Cr AC households, avg ~1.3 ACs/home)",
            "Replacement demand (lifespan ~8–10 years) + New first-time adopters (growing ~10–15% YoY)",
            "Average Selling Price (₹35,000 – ₹42,000 per AC)",
            "Exclusion of commercial/office HVAC if scoping strictly residential",
        ],
        "common_pitfalls": [
            "Forgetting to convert unit sales into INR revenue using Average Selling Price",
            "Ignoring first-time growth buyers (AC penetration in India is only 5-7%, so new adoption exceeds replacement!)",
        ],
    },
    {
        "id": "gurudwara-economy",
        "title": "Estimate the monthly operating cost & langar meals served by a major city Gurudwara (e.g. Bangla Sahib, Delhi).",
        "category": "Unconventional / Classic",
        "difficulty": "Hard",
        "approach_hint": "Bottom-Up (Langar Hall Seating × Batches/Day + Cost per Meal + Utilities)",
        "benchmark_range": "6 Lakh – 12 Lakh meals/month (₹1.5 Cr – ₹3.5 Cr/month cost)",
        "benchmark_low": 600000,
        "benchmark_high": 1200000,
        "unit": "meals/month",
        "expected_dimensions": [
            "Langar hall seating capacity (~600–1,000 people per pangat/batch) × batch duration (~30 mins)",
            "Operating hours (nearly 20–24 hrs/day) with Peak (lunch/dinner/weekends) vs Off-Peak occupancy",
            "Unit cost per meal (grains/dal/vegetables/ghee/LPG ~₹20–₹30/meal due to bulk procurement & volunteer seva)",
            "Other costs: Electricity/maintenance/staff salaries (offset by zero labor cost for volunteers)",
        ],
        "common_pitfalls": [
            "Forgetting volunteer labor (seva) drastically lowers staffing costs compared to a commercial restaurant",
            "Ignoring weekday vs weekend/festival surges",
        ],
    },
    {
        "id": "cricket-balls-india",
        "title": "Estimate the number of leather and tennis cricket balls sold annually in India.",
        "category": "Market Sizing",
        "difficulty": "Medium",
        "approach_hint": "Top-Down (Target Youth Population -> Casual vs Academy Players -> Consumption/Year)",
        "benchmark_range": "4 Crore – 10 Crore balls/year (40M–100M)",
        "benchmark_low": 40000000,
        "benchmark_high": 100000000,
        "unit": "balls/year",
        "expected_dimensions": [
            "Population aged 10–35 (~40–45% of 1.45B) -> Gender & active cricket-playing rate",
            "Split into Casual/Gully players (groups of ~12 sharing tennis balls) vs Club/Academy players (leather balls)",
            "Replacement frequency (tennis balls lost/worn every 2–3 weeks; leather balls per match/nets)",
        ],
        "common_pitfalls": [
            "Calculating per-person balls instead of per-group (10–15 players share 1 ball at a time!)",
            "Missing seasonal dip during monsoon or exam periods",
        ],
    },
]


def find_problem_by_id_or_title(problem_id: Optional[str], problem_text: str) -> Optional[Dict[str, Any]]:
    if problem_id:
        for p in GUESSTIMATE_PROBLEMS:
            if p["id"] == problem_id:
                return p
    norm = (problem_text or "").strip().lower()
    for p in GUESSTIMATE_PROBLEMS:
        if p["title"].strip().lower() == norm:
            return p
    return None
