# Universal Time-Series Forecasting

[![Test and deploy](https://github.com/omidabduli/lake-simulation-timeseries/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/omidabduli/lake-simulation-timeseries/actions/workflows/deploy-pages.yml)

**Live: https://omidabduli.github.io/lake-simulation-timeseries/**

[![Pull the water temperature up and the oxygen goes down](web/preview.png)](https://omidabduli.github.io/lake-simulation-timeseries/)

Pull the water temperature of a lake up and watch the oxygen react. Then ask the same kind of question with your own Excel file: you give it the past and a "what if" scenario, it forecasts the column you left empty, and it tells you how far you can trust the answer. Everything runs in your browser, so your data never leaves your computer.

## Why I built this

I love prediction. Building something that tells you what the future might look like makes almost any subject interesting to me, whether it is a lake, a market or a machine.

But a prediction is only worth something if it is honest. To predict well you have to be realistic: look at how a system actually works, not how you would like it to work. And even then you will often be wrong. What I like about forecasting is that it doesn't let you hide from that. You write down what you expect, reality answers, and you learn something. Every time, the next prediction gets a little closer to how things really are.

That is why I didn't want a black box. A model that says "oxygen will drop" without saying why is a number you can't learn from. So every forecast here comes with an explanation of which inputs drove it, and you can check whether the model learned something real or just something convenient.

I also wanted it to be open to anyone with a spreadsheet. You shouldn't need to write Python, and you shouldn't need a data science team to ask "what happens to my lake if the summer is two degrees warmer?"

## What it does

1. **Upload a workbook.** The first sheet is your history. Every other sheet is a scenario with the same columns, and the column you want to know left completely empty. You can leave several columns empty and choose between them.
2. **It checks the data.** German dates and decimal commas, placeholder values like `-999`, repeated dates, text columns and gaps are handled, and you get a list of everything that was noticed.
3. **The models compete.** A seasonal average, a linear model, boosted trees (XGBoost) and a mix of both have to forecast past periods they haven't seen. The best one wins, and a simpler one wins a near tie.
4. **You read the result.** The forecast against earlier years, a range around it, how much each input pushes the result, and the dates where your scenario goes beyond anything ever measured.
5. **You change the scenario.** Move a slider, for example water +2 °C, and the forecast follows at once.
6. **You export it** as Excel or CSV.

There is an example in `Example/Lake_Demo_2000_Rows.xlsx`: 2,000 days of a lake (air and water temperature, rain, wind, sunlight, lake level, phosphorus, chlorophyll and dissolved oxygen) and a 365-day warming scenario. One click in the tool runs it.

## What I found

The simple model won. Versions 1 and 2 of this project only used XGBoost. When I let a plain linear model compete on the example, it was better:

| Model | Error on years it had not seen (RMSE, mg/L) |
|---|---|
| Linear | 0.176 |
| Linear + trees | 0.178 |
| Boosted trees (XGBoost) | 0.191 |
| Seasonal average | 0.250 |

The old version reported an R² of 0.98 for the example. That sounds great, but oxygen in a lake follows the seasons so closely that simply knowing the date already gets you most of the way. So the app now compares itself with the seasonal average. On the last year, which was hidden until the end, the error is 25% smaller than that. The range that should contain 90% of the days contained 90%.

The linear model also does something trees can't: when the water gets warmer than ever measured, it keeps following the pattern. With summer water 4 °C warmer than in the scenario, the trees lower the oxygen by only 0.25 mg/L and the linear model by 0.8.

The example data is synthetic and much cleaner than real measurements. The scores show that the method works, not that lakes are easy to predict. On real data, expect lower ones.

A few things this tool is honestly not good at:

- **It forecasts scenarios, not the unknown.** You have to supply the future values of every other variable. The answer is only as realistic as the scenario you give it.
- **Beyond the measured range nobody can check it.** The app marks those dates. A straight line that continues is a reasonable guess, not knowledge.
- **The range covers the model's error, not yours.** If the scenario is wrong, the range doesn't know.
- **It shows what the model uses, not what causes what.** Two inputs that always move together share the credit.

## How it works

**Inputs.** Every driver is used as it is and as a running mean over the last 3 and 7 rows (you can choose others). Scenarios continue the running means from the last measurements. The time of year and the time of day are placed on a circle with sine and cosine, if the history is long enough to show them. The forecast column itself is never an input, and gaps in it are never filled.

**Choosing the model.** The history is cut into windows as long as your scenario. Each model is trained on what came before a window and has to forecast the window. The last window takes no part in the choice, and the score you see comes from it alone. The same file always gives the same model.

**The range.** It comes from the errors the model really made on unseen data (split conformal prediction), not from an assumed distribution.

**The explanation.** Each forecast is split into one part per input: weights for the linear model, exact TreeSHAP values for the trees. The parts add up to the forecast.

**The start page** needs no Python. The weights of the winning model are written to `web/demo.json`, and a few lines of JavaScript (`web/model.js`) do the rest. A test checks that both give the same numbers.

**No server.** The tool itself uses [stlite](https://github.com/whitphx/stlite), which runs the Streamlit app on Pyodide (Python compiled to WebAssembly) inside the browser. The first visit downloads about 50 MB.

```
forecast/    the calculations: data, features, models, pipeline, charts
app.py       the tool (Streamlit)
web/         the start page and the page that starts the tool in the browser
scripts/     builds the site and the numbers of the start page
tests/       checks of all of it
```

## Run it yourself

With Python 3.11 or newer:

```bash
pip install -r requirements.txt
streamlit run app.py
```

On macOS, XGBoost needs OpenMP (`brew install libomp`). You can also double-click `run.command`, which starts the app on port 8502.

With Docker:

```bash
docker compose -f docker/docker-compose.yml up --build -d
```

Then open http://localhost:8501.

To build and preview the website:

```bash
python3 scripts/build_site.py --serve
```

Then open http://127.0.0.1:8000/. The tests run with:

```bash
python -m unittest discover -s tests -v
```

After a change to the models or the example, `python scripts/export_demo.py` writes the numbers of the start page again. Every push to `main` runs the tests, builds the site and publishes it. A failing test stops that.

## Your own data

- **Sheet 1 (history):** a date column named `Date`, `Time`, `Datum` or `Zeit`, and at least 40 rows. The other columns are numbers.
- **Sheet 2 and later (scenarios):** the same columns, with the one you want to forecast left completely empty.

There is also a technical explanation in German (`docs/documentation_de.md`) and short, simple introductions in German and Persian (`docs/explanation_de.md`, `docs/explanation_fa.md`).

## License

Apache 2.0, see [LICENSE](LICENSE). Built with Streamlit, XGBoost, pandas, Plotly and stlite, and with the help of AI coding tools.

Made by [Omid Abduli](https://github.com/omidabduli).
