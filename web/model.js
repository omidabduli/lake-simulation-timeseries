// The calculations of the start page. No page elements in here, so that the
// tests can compare the results with the Python model.

/** Mean of the last `size` values. Before the first day nothing was changed. */
export function runningMean(values, size) {
  let sum = 0;
  return values.map((value, i) => {
    sum += value - (i >= size ? values[i - size] : 0);
    return sum / size;
  });
}

/** Oxygen for every day of the year. `changes` holds one list of daily changes per driver. */
export function oxygen(demo, changes) {
  const result = demo.forecast.slice();
  for (const [name, change] of Object.entries(changes)) {
    const { weights } = demo.drivers[name];
    const inputs = [change, ...demo.windows.map((size) => runningMean(change, size))];
    for (let day = 0; day < result.length; day++) {
      for (let k = 0; k < weights.length; k++) result[day] += weights[k] * inputs[k][day];
    }
  }
  return result;
}

/** Share of the normal distribution below z (Abramowitz and Stegun 26.2.17). */
export function shareBelow(z) {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const tail = (Math.exp((-z * z) / 2) / Math.sqrt(2 * Math.PI)) *
    t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - tail : tail;
}

/** Expected number of days below a limit, given the typical error of the model. */
export function daysBelow(values, limit, error) {
  return values.reduce((sum, value) => sum + shareBelow((limit - value) / error), 0);
}

/** A smooth hill of height 1 around one day. */
export const hill = (length, centre, width) =>
  Array.from({ length }, (_, day) => Math.exp(-(((day - centre) / width) ** 2)));
