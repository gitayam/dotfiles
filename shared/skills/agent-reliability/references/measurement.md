# Measurement and calibration

Record the harness/runtime revision, served model, invocation profile, task family,
deadline, permissions, scorer and sampling unit. Preserve individual attempts privately
and publish only redacted metadata and reproducible fixtures.

Classify startup failure, denied tool, missing artifact, invalid artifact, deadline,
provider error and accepted behavior separately. A combined failure rate is not a hang
rate. Quiet output is not a diagnosed hang. Compare cohorts only when their conditions
and acceptance checks are compatible.

Review what the tasks measure before trusting a score. Classify each by what a correct answer requires: selecting or copying values from the prompt, computing a value, writing code, or working in a repository with tools. Compare the size of the reference answer with the output cap, count public against hidden checks and negative controls per task, and check whether difficulty labels track the observed pass rate. A suite of select-and-copy questions measures reading and strict formatting; a two-file fix returned as one response does not measure navigation, iteration or recovery; and nothing measures orchestration unless a task scores decomposition, review of a planted defect, integration or recovery from a failed worker.

Qualify the scorer with correct and incorrect controls. Check the requested behavior,
including file/content/format constraints, rather than accepting the model's DONE text.
Do not execute candidate package scripts or generated code with operator credentials.

For small binomial samples, report a confidence interval and avoid product rankings.
Ten successes in ten trials do not establish universal reliability. Dependent refinement
stages are not independent trials. A nonsignificant dependence test does not prove
independence; redundant-attempt formulas require that assumption to be justified.

State whether a runner cancels after the first accepted result or waits for all jobs.
Include retries, review, cache usage, wall time and operator effort in cost per accepted
result. Keep historical study rates dated; qualify the current lane independently.
