# Required fields for each Ashby API call, copied from developers.ashbyhq.com.
# The validator, mock API, and loader all import this file.

REQUIRED = {
    "job.create": ["title", "teamId", "locationId"],
    "candidate.create": ["name"],
    "application.create": ["candidateId", "jobId"],
    "application.changeStage": ["applicationId", "interviewStageId"],
}

# Not required by Ashby, but we always send them,
# because a demo looks empty without them.
DEMO_REQUIRED = {
    "job.create": ["employmentType"],
    "candidate.create": ["email", "phoneNumber", "location"],
    "application.create": ["createdAt"],
}