import { scaleLinear } from '@visx/scale'
import { LinePath } from '@visx/shape'
import { useId } from 'react'
import type { ReliabilityCurve } from '../api/contracts'
import { integers, percent } from '../format'

const x = scaleLinear<number>({ domain: [0, 1], range: [62, 448] })
const y = scaleLinear<number>({ domain: [0, 1], range: [215, 20] })
const ticks = [0, 0.25, 0.5, 0.75, 1]

type Point = { predicted: number; observed: number; count: number }

export function ReliabilityChart({
  curves,
  method,
}: {
  curves: Record<string, ReliabilityCurve>
  method: 'sigmoid' | 'isotonic'
}) {
  const title = useId()
  const description = useId()
  const series = [
    { name: 'Raw logistic score', curve: curves.raw, tone: 'raw' },
    {
      name: method === 'sigmoid' ? 'Sigmoid calibration' : 'Isotonic calibration',
      curve: curves[method],
      tone: 'calibrated',
    },
  ].flatMap(({ name, curve, tone }) =>
    curve
      ? [
          {
            name,
            tone,
            brier: curve.brier,
            points: curve.bins.flatMap((bin) =>
              bin.count > 0 && bin.mean_probability != null && bin.observed_fraction != null
                ? [
                    {
                      predicted: bin.mean_probability,
                      observed: bin.observed_fraction,
                      count: bin.count,
                    },
                  ]
                : [],
            ),
          },
        ]
      : [],
  )

  if (!series.some(({ points }) => points.length)) {
    return <p className="muted">Reliability bins are unavailable for this evaluation.</p>
  }

  return (
    <>
      <svg
        className="reliability-chart"
        viewBox="0 0 480 270"
        role="img"
        aria-labelledby={title}
        aria-describedby={description}
      >
        <title id={title}>Held-out probability reliability</title>
        <desc id={description}>
          Mean predicted probability against observed phishing fraction. The dashed line indicates
          perfect calibration. The table below provides the measured data.
        </desc>
        {ticks.map((tick) => (
          <g key={tick} className="chart-tick">
            <line x1={x(0)} x2={x(1)} y1={y(tick)} y2={y(tick)} />
            <text x={x(0) - 10} y={y(tick) + 4} textAnchor="end">
              {tick * 100}%
            </text>
            <text x={x(tick)} y={y(0) + 19} textAnchor="middle">
              {tick * 100}%
            </text>
          </g>
        ))}
        <line className="ideal-line" x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} />
        <text className="chart-axis" x="255" y="257" textAnchor="middle">
          Mean predicted probability
        </text>
        <text className="chart-axis" transform="translate(13 118) rotate(-90)" textAnchor="middle">
          Observed phishing fraction
        </text>
        {series.map(({ name, tone, points }) => (
          <g key={name} className={'chart-series ' + tone}>
            <LinePath<Point>
              data={points}
              x={(point) => x(point.predicted)}
              y={(point) => y(point.observed)}
            />
            {points.map((point, index) => (
              <circle key={index} cx={x(point.predicted)} cy={y(point.observed)} r="4">
                <title>
                  {name +
                    ' · ' +
                    percent.format(point.observed) +
                    ' observed · ' +
                    integers.format(point.count) +
                    ' URLs'}
                </title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
      <ul className="chart-legend">
        {series.map(({ name, tone, brier }) => (
          <li key={name}>
            <span className={'legend-line ' + tone} />
            {name}
            <strong>Brier {brier.toFixed(5)}</strong>
          </li>
        ))}
        <li>
          <span className="legend-line ideal" />
          Perfect calibration
        </li>
      </ul>
      <details className="chart-data">
        <summary>View reliability data</summary>
        <table>
          <caption className="sr-only">Measured reliability bins</caption>
          <thead>
            <tr>
              <th scope="col">Series</th>
              <th scope="col">Predicted</th>
              <th scope="col">Observed</th>
              <th scope="col">URLs</th>
            </tr>
          </thead>
          <tbody>
            {series.flatMap(({ name, points }) =>
              points.map((point, index) => (
                <tr key={name + index}>
                  <td>{name}</td>
                  <td>{percent.format(point.predicted)}</td>
                  <td>{percent.format(point.observed)}</td>
                  <td>{integers.format(point.count)}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </details>
    </>
  )
}
