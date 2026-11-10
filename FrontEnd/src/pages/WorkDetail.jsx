import { Art, PageHeading } from '../components.jsx'

export default function WorkDetail({ work, loading }) {
  return (
    <section>
      <a className="text-link back-link" href="#/portfolio">← Terug naar portfolio</a>
      {work ? (
        <>
          <PageHeading title={work.title} subtitle={[work.medium, work.date.slice(0, 4), 'Persoonlijk project'].filter(Boolean).join('  •  ')} />
          <div className="detail-grid">
            <Art work={work} detail />
            <article className="panel work-info">
              <h2>Over dit werk</h2>
              <p className="subtitle description">{work.description || 'Bij dit werk is nog geen beschrijving toegevoegd.'}</p>
              <div className="work-themes">
                <p className="eyebrow">Thema’s</p>
                {work.tags.length ? <ul className="flex flex-wrap gap-2">
                  {work.tags.map((tag, index) => <li className={'tag tag-' + index % 3} key={tag}>{tag}</li>)}
                </ul> : <p className="subtitle">Geen thema’s toegevoegd.</p>}
              </div>
              <div className="detail-cta">
                <p className="eyebrow">Verder met AI</p>
                <h3>Ontdek wat dit werk zegt over je stijl en creatieve keuzes.</h3>
                <a className="pill primary" href={'#/atelier/' + work.id}>✦ Bespreek met AI</a>
              </div>
            </article>
          </div>
        </>
      ) : <h1 className="mt-6">{loading ? 'Kunstwerk laden…' : 'Kunstwerk niet gevonden'}</h1>}
    </section>
  )
}
