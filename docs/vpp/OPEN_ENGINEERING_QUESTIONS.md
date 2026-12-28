# Open engineering questions

Questions this prototype cannot answer from a desk, in the order in which they could stop the project. Each has the
cheapest next step.

| # | Question | Why it matters | What we assume today | Cheapest next step | Who is needed |
|---|---|---|---|---|---|
| Q1 | What does the backed-up circuit really draw in the evening? | Sets the size of the whole resource. In the simulation an error of 30% here takes 1 start in 60 below its reserve | 0.1 to 0.4 kW | Clamp meter or plug meter in 20 homes for two weeks | Households, a qualified person |
| Q2 | How many families say yes, and how often? | Half as many yes answers cut the benefit by 40% | 45% phone, 88% plug | A phone survey, then ten real requests without switching anything | Households, a consent form |
| Q3 | Will an inverter maker offer a battery mode with a remote request, a reserve and a delayed refill? | The refill is the main side effect, and only firmware can manage it | A fifth of homes have it | One technical meeting with one maker | Maker |
| Q4 | Can charge be measured well enough on an old lead-acid battery? | Without it the safety rules refuse the home | ±5 points | Bench test: one tubular battery, a shunt monitor, a measured discharge | Laboratory, qualified person |
| Q5 | What are the real losses from socket to socket? | They decide the refill and the money | 58% round trip for tubular | The same bench test, with a plug meter on the input | Laboratory |
| Q6 | Is a plug on the inverter's input safe for years of use? | Charging current, heat, dust, and what happens when it fails open | Certified plug, own timer | Check the plug's rating and certificate against the inverter's input current; heat test | Test laboratory |
| Q7 | Do shallow evening discharges shorten battery life? | Wear is the largest cost in the account | About ₹21 per kWh served | Ask a battery maker for its partial-discharge curve | Maker |
| Q8 | Do real transformers have the evening shape we assume? | No overload, no event | Synthetic | Three months of 15-minute data from five transformers | DISCOM |
| Q9 | Who would pay for 0.2 kW, and how much? | Energy alone does not pay | Nobody has been asked | A price range from one DISCOM or aggregator | DISCOM, regulator |
| Q10 | Does the state's demand flexibility rule accept a home battery that supplies only its own circuit? | Decides whether the DISCOM can count it | Unknown | A written question to the regulator's office | Regulator |
| Q11 | How is a reduction of 0.2 kW proved to an auditor? | One home's change is smaller than its daily variation | Circuit reading, capped | Compare plug meter and smart meter in the homes of Q1 | DISCOM |
| Q12 | What does the inverter do when its input comes and goes three times a week? | Relay life, warranty | No effect | Read the warranty terms, ask the maker | Maker |

## Questions the one-time test opened

| # | Question | Why it matters | Next step |
|---|---|---|---|
| Q13 | How much backup should stay: two hours or three? | Events cost four homes backup in cuts of about four hours. A longer reserve protects more and leaves fewer homes able to help | A new register with new seeds that compares reserves, after Q1 and a real outage record |
| Q14 | Does managed refill help when lines are also cut in turn? | It did not in the simulation | The same register |
| Q15 | Are the phases of real transformers balanced, and which phase is each home on? | On the demo street balance would relieve the transformer more than the event does. The grid check needs the phase of every home and today assumes it | One day of phase currents from five transformers |
| Q16 | How far does a backed-up circuit really stray from its survey? | Both safety checks allow for one standard error, and 24% of simulated runs used more. The right margin decides how many homes can help and how often a reserve is touched | Two weeks of circuit readings from twenty homes, beside their surveys |

## Answers that would end this version of the idea

- Q1 below 0.1 kW in most homes.
- Q4 no better than ±15 points at a price a programme can bear.
- Q9 below about ₹3,400 per kW and year, the best case in the cost table. The public figures we found are ₹2,000 and
  ₹2,820.

If that happens, the parts that remain useful are the forecast for transformers, the account of a reduction, and the same
event run on loads without a battery, such as pumps and water heaters.
