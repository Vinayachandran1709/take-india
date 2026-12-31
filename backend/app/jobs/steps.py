"""Extra work at the end of the 10-minute job. It never changes the result of the owner alerts."""

import time

# One slow account must not hold up the next run of the job.
LONGEST = 240


class Steps:
    def __init__(self, name):
        self.name, self.report, self.started = name, {}, time.monotonic()

    async def __call__(self, step, work):
        from app.core.observability import report_job_error

        if time.monotonic() - self.started > LONGEST:
            self.report[f"{self.name}_stopped"] = "time"
            return None
        try:
            return await work()
        except Exception as error:
            report_job_error(error)
            self.report[f"{self.name}_errors"] = self.report.get(f"{self.name}_errors", 0) + 1
            self.report[f"{self.name}_failed_step"] = step
