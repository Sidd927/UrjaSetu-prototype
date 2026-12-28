# Protocol: which evenings the demonstration shows

EXPLORATORY SYNTHETIC. Written on 27 December 2026, before any of the seeds below was run. The SHA-256 of this file is stored
in the result, so a later change to it shows. This is not a confirmatory experiment. It says which simulated evening is
ordinary, not how the product would do in a real neighbourhood.

## 1. Question

Seed 2026 has been the demonstration evening since the build. The 120 other evenings published in
`results/demo_context.json` show that it is far better than most. Which evening is ordinary, and which one goes badly?

## 2. What is run

* The 40-home scenario and its scripted last day (hot, weak wind, no transformer fault after 15:00).
* Product vpp-1.1: engine vpp-1.0, unchanged, with the grid check vpp-grid-1 and the accounts vpp-accounts-1.
* The operator accepts the proposed plan: forecast-led rotation, middle forecast, refill managed, base prices.
* Seeds 987001 to 987200. None of them appears in any earlier run or document of this project.
* Seed 2026, the present demonstration evening, by the same steps.
* Every seed is also run once without the grid check, to show what the check costs and what it prevents.

Seeds 1 to 120 were used to design the grid check. They are not used to choose an evening.

## 3. Population

An evening belongs to the population when the forecast asks for an event. Evenings without a need are counted and
reported, not used. When the grid check holds back every home, the evening stays in the population with nothing delivered
and no shortage cut.

## 4. Measures

**Primary, fixed now:** shortage cut, in kWh. This is the evening's supply shortage without the event less the shortage
with it, refill included. It is what the event is for, and a refill that lands in the shortage counts against it.

**Secondary, reported but not used to choose:** requested, possible, planned and delivered energy; delivered as a share of
requested; share of the shortage covered; homes eligible, held back, asked and started; stops by the safety check;
minutes with a phase over its rating, with and without the event; highest phase loading; largest rebound; hours of backup
lost; reserve breaches; operator, household and combined net.

## 5. Choice

* **Typical:** the evening whose primary measure is closest to the median of the population. It must have asked at least
  one home, or there is nothing to demonstrate. Ties go to the lowest seed.
* **Adverse:** the evening with the lowest primary measure among those that started an event in at least one home. Ties go
  to the lowest combined net, then to the lowest seed.
* **Favourable:** seed 2026, if its primary measure is at or above the 75th percentile of the population. If it is not,
  the evening closest to the 90th percentile takes its place, and the change is reported.

Percentiles are reported as the share of the population below a value plus half of those equal to it.

## 6. What happens next

The typical evening becomes the evening the demonstration opens with, whatever it shows. The other two are one click away.
No seed is dropped, replaced or run again to get a better picture. If the product changes later in a way that changes these
figures, the new run is reported next to this one.
