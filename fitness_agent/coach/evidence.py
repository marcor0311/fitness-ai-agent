"""Versioned evidence allowed in Lift Intelligence commentary."""

VERSION = "8.0.1"

REGISTRY = {
    "plotkin-2022": {
        "title": "Progressive overload without progressing load? The effects of load or repetition progression on muscular adaptations",
        "authors": "Plotkin et al.", "year": 2022, "journal": "PeerJ", "doi": "10.7717/peerj.14142",
        "url": "https://pubmed.ncbi.nlm.nih.gov/36199287/", "type": "Randomized controlled trial",
        "allowed": "Increasing repetitions at a fixed load is one observable form of progression.",
        "limits": "An eight-week group study cannot establish an individual's adaptations from one session.",
        "scopes": ("performance", "overload", "hypertrophy"),
    },
    "boudreaux-2018": {
        "title": "Validity of Wearable Activity Monitors during Cycling and Resistance Exercise",
        "authors": "Boudreaux et al.", "year": 2018, "journal": "Medicine & Science in Sports & Exercise",
        "doi": "10.1249/MSS.0000000000001471", "url": "https://pubmed.ncbi.nlm.nih.gov/29189666/",
        "type": "Criterion validity study",
        "allowed": "Wearable heart-rate accuracy varied by device and mode. Calories are estimates.",
        "limits": "Older devices and a specific protocol. Do not assign a device error margin or infer muscular effort.",
        "scopes": ("cardio",),
    },
    "robinson-2024": {
        "title": "Exploring the Dose-Response Relationship Between Estimated Resistance Training Proximity to Failure, Strength Gain, and Muscle Hypertrophy: A Series of Meta-Regressions",
        "authors": "Robinson et al.", "year": 2024, "journal": "Sports Medicine",
        "doi": "10.1007/s40279-024-02069-2", "url": "https://pubmed.ncbi.nlm.nih.gov/38970765/",
        "type": "Meta-regressions",
        "allowed": "Proximity to failure is relevant to hypertrophy research, and it is unobserved by this report.",
        "limits": "Study RIR was estimated. Do not infer RIR, actual hypertrophy, or individualized training targets.",
        "scopes": ("hypertrophy",),
    },
    "hopkins-2000": {
        "title": "Measures of reliability in sports medicine and science",
        "authors": "Hopkins", "year": 2000, "journal": "Sports Medicine",
        "doi": "10.2165/00007256-200030010-00001", "url": "https://pubmed.ncbi.nlm.nih.gov/10907753/",
        "type": "Methods review",
        "allowed": "Repeat comparable measurements help put isolated changes in context.",
        "limits": "This report has no individualized measurement error estimate or significance threshold.",
        "scopes": ("performance", "overload"),
    },
}

VERIFIED_AT = "2026-11-26"
