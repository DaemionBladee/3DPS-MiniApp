import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ErrorState, LoadingState } from '../../components/ui/States'
import { apiDownload } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import { BriefEditor, DesignFilePicker, PublishForm, ScopeEditor } from './DesignForms'
import { PricingPanel } from '../pricing/PricingPanel'
import { ProofViewer } from './ProofViewer'
import type { DesignBrief, DesignFile } from './types'
import { useDesign } from './useDesign'

export function DesignPage({ owner = false }: { owner?: boolean }) {
  const { designId, requestId } = useParams(), { session } = useAuth()
  const design = useDesign(designId, requestId)
  const [step, setStep] = useState(0), [dirty, setDirty] = useState(false), [feedback, setFeedback] = useState(''), [fixtureConfirmed, setFixtureConfirmed] = useState(false), [downloadError, setDownloadError] = useState<string | null>(null)
  const { mutate } = design
  const markDirty = useCallback((value: boolean) => setDirty(value), [])
  const saveBrief = useCallback((brief: DesignBrief) => mutate('brief', { brief }, false, 'PATCH'), [mutate])
  if (!session) return <ErrorState title="Sign in to view designs" description="Design projects require an authenticated session." />
  if (design.query.isPending) return <LoadingState label="Loading private design project…" />
  if (design.query.isError || !design.query.data) return <div className="dashboard printing-page"><ErrorState title="Design unavailable" description="Check your connection and access. Earlier saved design drafts may need initialization." onRetry={() => { void design.query.refetch() }} />{requestId && <Button disabled={design.busy} onClick={design.initialize}>Initialize earlier design draft</Button>}</div>
  const data = design.query.data
  const editable = !owner && data.request.status === 'draft' && data.request.customer_id === session.user.id
  const disabled = design.busy || !!design.error
  const run = (action: string, body: object = {}, ownerAction = false) => { void design.mutate(action, body, ownerAction).catch(() => undefined) }
  const download = (file: DesignFile) => { void apiDownload(`/files/${file.id}/download`, file.original_name).catch(() => setDownloadError('The private file could not be downloaded. Check your session.')) }
  const latest = data.versions.find(version => version.id === data.latest_version_id)
  const fileChoices = [...data.working_files, ...data.versions.flatMap(version => [version.preview, ...(version.manufacturing_file ? [version.manufacturing_file] : [])])].filter((file, index, all) => all.findIndex(other => other.id === file.id) === index)
  const missing = ([
    ['project description', data.brief.description],
    ['intended use', data.brief.intended_use],
    ['dimensions', data.brief.dimensions],
    ['tolerances', data.brief.tolerances],
  ] as const).filter(([, value]) => value.trim().length < 3).map(([name]) => name)

  function goToStep(index: number) {
    setStep(index)
    document.querySelector('.print-steps')?.scrollIntoView?.()
  }
  return <div className="dashboard printing-page design-page">
    <Link className="print-back" to={owner ? '/owner#projects' : '/app#projects'}>← {owner ? 'Owner workspace' : 'Your projects'}</Link>
    <section className="welcome-row"><div><p className="eyebrow">PRIVATE DESIGN PROJECT</p><h1>{editable ? 'Your design draft' : 'Design request details'}</h1><p>{owner ? `Customer: ${data.customer_display_name}` : 'Brief, scope and exact-version proof review.'}</p></div><Badge tone="accent">Simulation only</Badge></section>
    <Card className="print-notice">
      <strong>{data.state.replaceAll('_', ' ')} · Revision {data.request.revision}</strong>
      <p>{data.notice}</p>
      {!editable && <nav className="jump-links" aria-label="Design sections">
        <a href="#scope">Scope</a>
        <a href="#proofs">Proofs</a>
        {data.request.service_type === 'design_and_print' && <a href="#printing">Printing</a>}
      </nav>}
    </Card>
    {design.error && <Card role="alert"><h2>Design change needs attention</h2><p>{design.error.message}</p><div className="print-actions"><Button disabled={design.busy} onClick={design.retry}>Retry exact change</Button><Button disabled={design.busy} variant="secondary" onClick={() => { void design.reload().then(() => setDirty(false)).catch(() => undefined) }}>Reload saved design</Button></div></Card>}
    {data.request.status === 'submitted' && <PricingPanel key={data.request.id} requestId={data.request.id} version={data.request.version} owner={owner} design scopeId={data.scopes.at(-1)?.id} />}
    {downloadError && <p role="alert">{downloadError}</p>}
    {editable && <nav className="print-steps" aria-label="Design intake steps">{['Brief', 'References', 'Review'].map((label,index) => <Button key={label} disabled={disabled || dirty} variant={step === index ? 'primary' : 'secondary'} aria-current={step === index ? 'step' : undefined} onClick={() => goToStep(index)}>{index+1}. {label}</Button>)}</nav>}
    {editable && step === 0 ? <Card><BriefEditor key={design.epoch} brief={data.brief} combined={data.request.service_type === 'design_and_print'} disabled={disabled} paused={!!design.error} save={saveBrief} dirty={markDirty} /></Card> : (!editable || step === 2) && <Card><h2>Design brief</h2><p className="design-copy">{data.brief.description}</p><dl className="design-details"><div><dt>Intended use</dt><dd>{data.brief.intended_use}</dd></div><div><dt>Dimensions</dt><dd>{data.brief.dimensions} · {data.brief.units}</dd></div><div><dt>Tolerances</dt><dd>{data.brief.tolerances}</dd></div><div><dt>Manufacturing preferences</dt><dd>{data.brief.manufacturing_preferences || 'None specified'}</dd></div><div><dt>Desired completion</dt><dd>{data.brief.desired_completion_date || 'To discuss'}</dd></div><div><dt>Requested deliverables</dt><dd>{data.brief.delivery_kind}</dd></div></dl>{data.brief.special_requirements && <div className="print-special"><Badge>Special requirements</Badge><p>{data.brief.special_requirements}</p></div>}</Card>}
    {(!editable || step > 0) && <Card><h2>Private references</h2>{data.references.length ? <ul className="request-list">{data.references.map(file => <li key={file.id} className="request-row"><p>{file.original_name} · {file.size_bytes.toLocaleString()} bytes · format checked</p><Button variant="secondary" onClick={() => download(file)}>Download reference {file.original_name}</Button>{editable && <Button variant="ghost" disabled={disabled || dirty} onClick={() => run('remove-reference', { file_id: file.id })}>Remove reference {file.original_name}</Button>}</li>)}</ul> : <p>No reference attachments. A complete design brief can be submitted without model files.</p>}{editable && step === 1 && <DesignFilePicker disabled={disabled || dirty} purpose="design_reference" onFile={file => { void design.transfer(file, 'design_reference') }} />}</Card>}
    {design.progress !== null && <Card role="status"><p>Uploading private file…</p><progress max={100} value={design.progress} aria-label="Design file upload progress" /><p>{design.progress}% transferred; structural validation follows.</p><Button variant="secondary" onClick={design.cancel}>Cancel design upload</Button></Card>}
    {editable && step === 2 && missing.length > 0 && <div role="alert">
      <p>Complete these fields with at least three characters each: {missing.join(', ')}. Enter “Not sure” if you need advice.</p>
      <Button variant="ghost" onClick={() => goToStep(0)}>Edit brief</Button>
    </div>}
    {editable && <div className="print-bottom-bar"><p role="status">{design.busy ? 'Saving securely…' : dirty ? 'Draft autosave pending…' : 'All design changes saved'}</p>{step < 2 ? <Button disabled={disabled || dirty} onClick={() => goToStep(step + 1)}>Continue design intake</Button> : <Button disabled={disabled || dirty || missing.length > 0} onClick={() => run('submit')}>Submit design brief</Button>}</div>}
    {!editable && <Card id="scope"><h2>Scope proposals and agreements</h2>{data.scopes.length === 0 && <p>Owner scoping has not started.</p>}{data.scopes.map(scope => <article key={scope.id} className="request-row"><h3>Scope {scope.number} · {scope.agreed ? 'Simulation agreement recorded' : 'Unapproved proposal'}</h3><p className="design-copy">{scope.scope.deliverables}</p><p>{scope.scope.permitted_revisions} permitted revision(s) after the first proof.</p><p>Exclusions: {scope.scope.exclusions || 'None stated'}</p><p>{scope.scope.includes_digital_delivery ? 'Includes digital delivery rights. File release is unavailable in simulation.' : 'Manufacturing-only scope; no downloadable source-file rights.'}</p>{!owner && data.state === 'scoping' && scope.id === data.scopes.at(-1)?.id && <Button disabled={disabled} onClick={() => run('scope-agreements', { scope_id: scope.id })}>Agree to simulation scope {scope.number}</Button>}</article>)}</Card>}
    {owner && data.request.status === 'submitted' && !data.linked_print_request && <Card><ScopeEditor combined={data.request.service_type === 'design_and_print'} disabled={disabled} propose={(scope, reason) => run('scopes', { scope, reason }, true)} /></Card>}
    {owner && data.state === 'awaiting_payment' && <Card><h2>Explicit simulation fixture</h2><p>No quote or payment service exists yet. This fixture simulates an accepted test quote and a paid design stage; it cannot authorize live work or printing.</p><label className="print-checkbox"><input type="checkbox" checked={fixtureConfirmed} onChange={event => setFixtureConfirmed(event.target.checked)} />I confirm this is a simulation with no real funds</label><Button disabled={disabled || !fixtureConfirmed} onClick={() => run('simulation-fixture', { confirm_simulation: true, reason: 'Owner explicitly activated the simulation-only quote and paid design fixture.' }, true)}>Start simulation-paid fixture</Button></Card>}
    {owner && data.simulation_fixture && !data.linked_print_request && ['designing','customer_review','approved'].includes(data.state) && <Card><h2>Simulation proof workspace</h2><p>Upload a safe review preview; manufacturing models stay private to the Owner.</p><DesignFilePicker disabled={disabled} purpose="design_proof" onFile={file => { void design.transfer(file, 'design_proof') }} /><DesignFilePicker disabled={disabled} purpose="design_manufacturing" onFile={file => { void design.transfer(file, 'design_manufacturing') }} /><PublishForm files={fileChoices} disabled={disabled} publish={(preview, model, notes) => run('versions', { preview_file_id: preview, manufacturing_file_id: model, manufacturing_ready: !!model, release_notes: notes }, true)} /></Card>}
    {!editable && <Card id="proofs"><h2>Published proof versions</h2>{data.versions.length === 0 && <p>No proof has been published. Scoping requires no STL or printer.</p>}{data.versions.map(version => <article key={version.id} className="request-row"><h3>Proof version {version.number}{version.id === data.approved_version_id ? ' · approved' : version.id === data.latest_version_id ? ' · current' : ' · historical'}</h3><p>{version.release_notes}</p><p>{version.manufacturing_ready ? 'Owner marked a manufacturing model ready for review.' : 'No manufacturing-ready model is linked.'}</p><ProofViewer file={version.preview} />{version.review && <p>Customer review: {version.review.decision.replaceAll('_',' ')} · {version.review.feedback}</p>}</article>)}</Card>}
    {!owner && data.state === 'customer_review' && latest && <Card><h2>Review exact proof version {latest.number}</h2><label htmlFor="design-feedback">Customer feedback</label><textarea id="design-feedback" className="design-feedback" maxLength={2000} disabled={disabled} value={feedback} onChange={event => setFeedback(event.target.value)} /><div className="print-actions"><Button disabled={disabled} onClick={() => run('reviews', { design_version_id: latest.id, decision: 'approved', feedback })}>Approve proof version {latest.number}</Button><Button variant="secondary" disabled={disabled || feedback.trim().length < 3} onClick={() => run('reviews', { design_version_id: latest.id, decision: 'changes_requested', feedback })}>Request revision of version {latest.number}</Button></div><p>This approves only this published version, without live work, payment or digital release.</p></Card>}
    {!editable && data.request.service_type === 'design_and_print' && <Card id="printing"><h2>Combined service progress</h2><p>Design stage: {data.state.replaceAll('_',' ')}. {data.linked_print_request ? `Printing stage: ${data.linked_print_request.status}, independently tracked.` : 'Printing stage has not been created.'}</p>{data.linked_print_request && <Link className="button button--secondary" to={owner ? `/owner/requests/${data.linked_print_request.id}` : `/app/requests/${data.linked_print_request.id}`}>Open linked printing request</Link>}{owner && data.state === 'approved' && latest?.manufacturing_ready && !data.linked_print_request && <Button disabled={disabled} onClick={() => run('create-print-request', { design_version_id: latest.id }, true)}>Create linked printing draft</Button>}{owner && data.linked_print_request?.status === 'draft' && <Button disabled={disabled} onClick={() => run('attach-print-model', { expected_version: data.linked_print_request?.version }, true)}>Attach approved manufacturing model</Button>}<p>Printing still needs a cleared manufacturing model, complete print specifications and its own future quotation/payment. No design-stage payment transfers.</p></Card>}
  </div>
}
