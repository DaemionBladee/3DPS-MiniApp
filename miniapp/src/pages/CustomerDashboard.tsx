import { useRef } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, ArrowRight, FolderOpen, Plus, X, LockKeyhole } from 'lucide-react'
import { DesignQueue } from '../features/design/DesignQueue'
import { useAuth } from '../features/auth/context'
import { RequestWorkspace } from '../features/requests/RequestWorkspace'
import { Button } from '../components/ui/Button'

const services = [
  {
    title: '3D printing',
    description: 'Print from an existing 3D model.',
    image: 'gear',
    to: '/app/requests/new',
    detail: 'STL, 3MF or OBJ files',
  },
  {
    title: 'Custom design',
    description: 'Turn your idea into a 3D model.',
    image: 'design',
    to: '/app/requests/design',
    detail: 'Start with a brief or sketch',
  },
  {
    title: 'Design + print',
    description: 'From initial sketch to finished print.',
    image: 'layers',
    to: '/app/requests/design?service=combined',
    detail: 'Approve the design before printing',
  },
]

export default function CustomerDashboard() {
  const { session } = useAuth()
  const picker = useRef<HTMLDialogElement>(null)
  const start = () => picker.current?.showModal()
  return (
    <div className="dashboard">
      <section className="hero" aria-labelledby="customer-title">
        <img className="hero-art" alt="" src="/studio/studio.webp" fetchPriority="high" />
        <div className="hero-copy">
          <p className="mode">
            <span />
            {session ? 'Simulation mode' : 'Studio preview'}
          </p>
          <h1 id="customer-title">
            Your next idea, <br />
            <span>made real.</span>
          </h1>
          <p className="intro">3D printing and custom design, all in one place.</p>
          <Button onClick={start}>
            <Plus size={20} />
            Start a project
          </Button>
        </div>
      </section>
      <section aria-labelledby="services-title">
        <div className="section-heading">
          <h2 id="services-title">Our services</h2>
        </div>
        <div className="service-grid">
          {services.map(({ title, description, image, to }) => (
            <Link className="card service" key={title} to={to}>
              <img src={`/studio/${image}.webp`} alt="" />
              <div>
                <h3>{title}</h3>
                <p>{description}</p>
              </div>
              <ArrowUpRight aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
      <section id="projects" tabIndex={-1} aria-labelledby="projects-title">
        <div className="section-heading">
          <h2 id="projects-title">My projects</h2>
          <LockKeyhole size={17} />
        </div>
        {session ? (
          <div className="project-grid">
            <div className="card">
              <h2>Project drafts</h2>
              <RequestWorkspace />
            </div>
            <DesignQueue />
          </div>
        ) : (
          <div className="card preview-projects">
            <div className="tile">
              <FolderOpen />
            </div>
            <div>
              <h3>No projects yet</h3>
              <p>Open 3DPS in Telegram to save drafts and track requests.</p>
            </div>
            <button onClick={start}>
              Explore services <ArrowRight />
            </button>
          </div>
        )}
      </section>
      <dialog ref={picker} className="sheet" aria-labelledby="picker-title">
        <div className="section-heading">
          <h2 id="picker-title">Start a project</h2>
          <button className="icon-button" aria-label="Close services" onClick={() => picker.current?.close()}>
            <X />
          </button>
        </div>
        {services.map(({ title, to, detail, image }) => (
          <Link key={title} className="choice" to={to}>
            <img src={`/studio/${image}.webp`} alt="" />
            <div>
              <h3>{title}</h3>
              <p>{detail}</p>
            </div>
            <ArrowRight />
          </Link>
        ))}
        <p className="info">
          {session
            ? 'Simulation only. No live orders or payments.'
            : 'Explore any form. Saving requires Telegram sign-in.'}
        </p>
      </dialog>
    </div>
  )
}
