ROLES = {
    "Citizen": "May send citizen flood reports.",
    "Staff": "May review reports, open/close incidents and record monitoring.",
    "Both": "May do everything a Citizen and a Staff account can do.",
}

ACTIVE_STATES = {
    "1": "Active - may perform new actions.",
    "0": "Inactive - blocked from new actions; earlier records are kept.",
}

LOCATION_TYPES = {
    "Road": "A roadway point. Needs a road name and lane count; can receive road-passability assessments.",
    "Residential": "A residential cluster or sitio. Needs a site name and household estimate; never receives road assessments.",
}

INCIDENT_STATES = {
    "Open": "The flooding occurrence is still being managed.",
    "Closed": "The occurrence has ended. It is kept as history and is never reopened.",
}

REVIEW_STATES = {
    "Pending": "Not yet reviewed by staff.",
    "Accepted": "Reviewed and linked to exactly one incident at the same point.",
    "Rejected": "Reviewed and not linked; a reason is recorded.",
}

TRENDS = {
    "Rising": "Water level is increasing.",
    "Steady": "Water level is unchanged.",
    "Receding": "Water level is decreasing.",
    "Unknown": "A direction of change could not be established.",
}

PASSABILITY = {
    "Passable": "No recorded passage restriction at that observation.",
    "Restricted": "Passage subject to a stated limitation (an explanation is required).",
    "Impassable": "Passage was recorded as unavailable at that observation.",
    "Unknown": "The passage condition could not be determined at that observation.",
}

PASSABILITY_DISCLAIMER = (
    "Passability describes recorded conditions at one observation; "
    "it is not a permanent road classification or a guarantee that travel is safe."
)
