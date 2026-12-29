import { useCopy } from '../i18n/language'
import { Link } from 'react-router-dom'
import { ArrowRight, PenTool, FolderOpen, ShieldCheck } from 'lucide-react'
import { DesignQueue } from '../features/design/DesignQueue'
import { useAuth } from '../features/auth/context'
import { RequestWorkspace } from '../features/requests/RequestWorkspace'
import { WorkspaceTile } from '../components/ui/WorkspaceTile'

const services = [
  { title: '3D printing', image: 'gear', to: '/app/requests/new' },
  { title: 'Custom design', image: 'design', to: '/app/requests/design' },
  { title: 'Design and Print', image: 'layers', to: '/app/requests/design?service=combined' },
]

export default function CustomerDashboard({ projects }: { projects: boolean }) {
  const copy = useCopy()
  const { session } = useAuth()
  return (
    <div className={projects ? 'dashboard' : 'dashboard catalog'}>
      <section hidden={projects} className="hero" aria-labelledby="customer-title">
        <div className="sample-proof">
          <img
            className="hero-art"
            alt=""
            width={1304}
            height={717}
            src="/studio/studio.webp"
            fetchPriority="high"
          />
        </div>
        <h1 id="customer-title">
          {copy('Your next idea,')} <br />
          {copy('made real.')}
        </h1>
      </section>
      <section hidden={projects} className="services" aria-labelledby="services-title">
        <h2 id="services-title">{copy('Services')}</h2>
        <div className="service-grid">
          {services.map(({ title, image, to }) => (
            <Link className="service" key={title} to={to}>
              <img src={`/studio/${image}.webp`} alt="" width={420} height={420} />
              <h3>{copy(title)}</h3>
              <ArrowRight size={22} aria-hidden="true" />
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
            <Link to="/app">
              {copy('Explore services')} <ArrowRight />
            </Link>
          </div>
        )}
      </section>
    </div>
  )
}
