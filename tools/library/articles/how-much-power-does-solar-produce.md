---
title: How much electricity does a solar system produce?
summary: Generation depends on sunlight, panel temperature, shade, dust and equipment losses. Engineers bundle these into a "performance ratio" to turn system size into units per day.
category: basics
order: 4
audience: homes and businesses
aliases: [generation, yield, specific yield, performance ratio, cuf, capacity utilisation factor, units per day]
dyk: a solar system in Kerala usually produces a little more in March and April than in the hotter-feeling days of May, because heat lowers panel efficiency and pre-monsoon cloud builds up.
facts:
  - Formula: kWp × peak sun hours × performance ratio
  - Typical performance ratio: About 75% to 85%
  - Kerala estimate: About 3.5 to 4 units per kWp per day, averaged over the year
  - 3 kW example: Around 350 units a month on average
  - Biggest losses: Heat, inverter conversion, dust, wiring, shade
see_also: [sunlight-and-peak-sun-hours, kw-vs-kwh, how-to-size-a-solar-system, degradation-and-warranties]
sources:
  - title: "NREL PVWatts Calculator"
    url: https://pvwatts.nrel.gov/
---
The single most useful number in solar is how many units (kWh) a system will produce. Here is how engineers estimate it, and why real output differs from the label.

## The basic formula

> **Daily generation (kWh) ≈ system size (kWp) × peak sun hours × performance ratio**

- **System size** is the total panel rating in kWp. See [[kw-vs-kwh]].
- **Peak sun hours** is the day's sunlight expressed as hours of full-strength sun. See [[sunlight-and-peak-sun-hours]].
- **Performance ratio** (PR) is the share of that ideal energy that actually reaches your meter after all losses.

Example: a 3 kWp system, 4.3 peak sun hours and a PR of 0.82 gives 3 × 4.3 × 0.82 ≈ 10.6 kWh a day, or about 320 units a month. Our own 3 kW proposals quote about 11 to 12 units a day averaged across the year, around 350 a month. See the [[guide:3kw|3 kW system guide]].

## Where the losses go

| Loss | Why it happens | Rough size |
|---|---|---|
| Temperature | Hot cells produce less. Rooftop panels often run 20 to 30 °C above air temperature. | Often the biggest, several % |
| Inverter | Converting DC to AC | About 2% to 4% |
| Dust and soiling | Dirt blocks light | 1% to 5%+, depending on cleaning |
| Wiring | Resistance in DC and AC cables | 1% to 2% |
| Mismatch | Panels in a string are never perfectly identical | About 1% to 2% |
| Shade | Trees, tanks, parapets, neighbouring buildings | 0% to a lot |
| Ageing | Panels slowly lose output over the years | About 0.4% to 0.7% a year |

A well-designed, shade-free rooftop system in India typically achieves a performance ratio of roughly 75% to 85%.

## Specific yield and CUF

Two other ways to describe the same thing:

- **Specific yield**: units per kWp per year. In Kerala, a good rooftop system typically gives somewhere around 1,300 to 1,450 kWh per kWp per year, depending on site and weather.
- **Capacity utilisation factor (CUF)**: actual annual energy divided by what the system would make running at full rated power all 8,760 hours of the year. Rooftop solar in India typically has a CUF in the mid-teens, around 14% to 17%. It is widely used in commercial contracts and tenders.

## Day to day, month to month

Generation follows the weather. A clear day may give 4 to 5 units per kWp. A heavy monsoon day may give one or two. That's why sizing uses yearly averages, and why [[net-metering]] matters: it lets sunny-day surplus offset cloudy-day shortfall.

**Watch out:** Be wary of any quote that promises a fixed number of units every single day, or "guaranteed" zero bills. Honest estimates are averages with a range.

## How to check your own system

Your inverter app shows daily, monthly and lifetime kWh. Compare each month with the same month last year rather than with the month before, because seasons change output a lot. A sudden drop on a clear day usually means dirt, shade, a tripped breaker or a fault. See [[net-meter-and-monitoring]].
