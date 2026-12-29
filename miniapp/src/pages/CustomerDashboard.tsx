import { useCopy } from '../i18n/language'
import { useRef } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight, ArrowRight, PenTool, FolderOpen, Plus, X, ShieldCheck } from 'lucide-react'
import { DesignQueue } from '../features/design/DesignQueue'
import { useAuth } from '../features/auth/context'
import { RequestWorkspace } from '../features/requests/RequestWorkspace'
import { WorkspaceTile } from '../components/ui/WorkspaceTile'
import { Button } from '../components/ui/Button'

const services = [
  {
    title: '3D printing',
    description: 'Upload an STL, 3MF or OBJ file.',
    image: 'gear',
    to: '/app/requests/new',
    detail: 'I have a model ready to print',
  },
  {
    title: 'Custom design',
    description: 'Start with a sketch or description.',
    image: 'design',
    to: '/app/requests/design',
    detail: 'I only need a digital model',
  },
  {
    title: 'Design + print',
    description: 'Approve the model, then print it.',
    image: 'layers',
    to: '/app/requests/design?service=combined',
    detail: 'I need a design and a physical print',
  },
]

export default function CustomerDashboard({ projects }: { projects: boolean }) {
  const copy = useCopy()

  const { session } = useAuth()
  const picker = useRef<HTMLDialogElement>(null)
  const start = () => picker.current?.showModal()
  return (
    <div className="dashboard">
      <section hidden={projects} className="hero" aria-labelledby="customer-title">
        <img className="hero-art" alt="" src="/studio/studio.webp" fetchPriority="high" />
        <div className="hero-copy">
          <p className="mode">
            <span />
            {session ? copy('Simulation mode') : copy('Studio preview')}
          </p>
          <h1 id="customer-title">
            {copy('Your next idea,')} <br />
            <span>{copy('made real.')}</span>
          </h1>
          <p className="intro">{copy('Choose a service to save your first draft.')}</p>
          <Button onClick={start}>
            <Plus size={20} />
            {copy('Start a project')}
          </Button>
        </div>
      </section>
      <section hidden={projects} aria-labelledby="services-title">
        <div className="section-heading">
          <h2 id="services-title">{copy('Choose a service')}</h2>
        </div>
        <div className="service-grid">
          {services.map(({ title, description, image, to }) => (
            <Link className="card service" key={title} to={to}>
              <img src={`/studio/${image}.webp`} alt="" />
              <div>
                <h3>{copy(title)}</h3>
                <p>{copy(description)}</p>
              </div>
              <ChevronRight aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
      <section hidden={!projects} id="projects" tabIndex={-1} aria-labelledby="projects-title">
        <div className="section-heading">
          <h1 id="projects-title">{copy('My projects')}</h1>
          <span className="private">
            <ShieldCheck size={16} /> {copy('Private')}
          </span>
        </div>
        {session ? (
          <div className="project-grid">
            <WorkspaceTile
              title="Project drafts"
              description="Resume a draft or check a submitted request."
              icon={FolderOpen}
            >
              <div className="card">
                <h2>{copy('Project drafts')}</h2>
                <RequestWorkspace initiallyOpen />
              </div>
            </WorkspaceTile>
            <WorkspaceTile
              title="Your design projects"
              description="Review briefs, scope proposals and design proofs."
              icon={PenTool}
            >
              <DesignQueue initiallyOpen />
            </WorkspaceTile>
          </div>
        ) : (
          <div className="card preview-projects">
            <div className="tile">
              <FolderOpen />
            </div>
            <div>
              <h3>{copy('No projects yet')}</h3>
              <p>{copy('Open 3DPS in Telegram to save drafts and track requests.')}</p>
            </div>
            <button onClick={start}>
              {copy('Explore services')} <ArrowRight />
            </button>
          </div>
        )}
      </section>
      <dialog ref={picker} className="sheet" aria-labelledby="picker-title">
        <div className="section-heading">
          <h2 id="picker-title">{copy('Start a project')}</h2>
          <button
            className="icon-button"
            aria-label={copy('Close services')}
            onClick={() => picker.current?.close()}
          >
            <X />
          </button>
        </div>
        <p className="question">{copy('What do you need?')}</p>
        {services.map(({ title, to, detail, image }) => (
          <Link key={title} className="choice" to={to}>
            <img src={`/studio/${image}.webp`} alt="" />
            <div>
              <h3>{copy(title)}</h3>
              <p>{copy(detail)}</p>
            </div>
            <ChevronRight />
          </Link>
        ))}
        <p className="info">
          {session
            ? copy('Simulation only. No live orders or payments.')
            : copy('Explore any form. Saving requires Telegram sign-in.')}
        </p>
      </dialog>
    </div>
  )
}
