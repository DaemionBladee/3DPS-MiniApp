import { useCopy } from '../../i18n/language'

export function IntakeGuide({ design = false }: { design?: boolean }) {
  const copy = useCopy()
  const steps = ['Save draft', design ? 'Add details' : 'Add files', 'Review & send']
  return (
    <ol className="intake-guide" aria-label={copy('Your next steps')}>
      {steps.map((label, index) => (
        <li key={label} aria-current={index === 0 ? 'step' : undefined}>
          <span aria-hidden>{index + 1}</span>
          {copy(label)}
        </li>
      ))}
    </ol>
  )
}
