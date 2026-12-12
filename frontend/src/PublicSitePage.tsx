import { useEffect, useState } from 'react'
import { LegalDocumentBody } from './LegalDocumentModal'
import { PRIVACY_POLICY, SUPPORT_CONTACT_EMAIL } from './legalContent'
import './PublicSitePage.css'

type Page = 'about' | 'privacy' | 'digest'

type PrepDigestItem = {
  title: string
  url: string
  source: string
  published: string
  summary: string
  is_coalfields: boolean
  coalfields_matches: string[]
}

type PrepDigestSource = {
  name: string
  url: string
  feed_url: string
  status: string
  items_found: number
  error?: string | null
}

type PrepDigestPayload = {
  generated_at: string
  window_days: number
  cache: { status: string; seconds: number }
  sources: PrepDigestSource[]
  coalfields_terms: string[]
  items: PrepDigestItem[]
  basketball?: {
    status: string
    through?: string
    note?: string
    scores_found: number
    score_rows: PrepBasketballGame[]
    spotlight_rows: PrepBasketballGame[]
    manual_checks: { name: string; url: string }[]
  }
  manual_checks: { name: string; url: string }[]
}

type PrepBasketballGame = {
  date: string
  time: string
  away: string
  home: string
  away_region: string
  home_region: string
  score?: string | null
  box_score?: string | null
  coalfields_matches: string[]
}

const PUBLIC_API_BASE = import.meta.env.DEV ? '/api' : ''

const COPY = {
  about: {
    title: 'About — Friday Night Dynasty',
    description:
      'Friday Night Dynasty is a free browser game about coaching a high school football program through seasons, games, and the offseason.',
  },
  privacy: {
    title: 'Privacy Policy — Friday Night Dynasty',
    description:
      'How Friday Night Dynasty collects information, uses cookies, and works with Google AdSense.',
  },
  digest: {
    title: 'Coalfields Wire Daily Prep Digest',
    description:
      'West Virginia prep news from the last 12 days, coalfields markers, and manual Facebook checks.',
  },
} as const

export default function PublicSitePage({ page }: { page: Page }) {
  useEffect(() => {
    const meta = COPY[page]
    document.title = meta.title
    document.body.dataset.page = 'public'
    let tag = document.querySelector('meta[name="description"]')
    if (!tag) {
      tag = document.createElement('meta')
      tag.setAttribute('name', 'description')
      document.head.appendChild(tag)
    }
    tag.setAttribute('content', meta.description)
    return () => {
      delete document.body.dataset.page
    }
  }, [page])

  return (
    <div className={page === 'digest' ? 'fnd-public fnd-public--wire' : 'fnd-public'}>
      <header className="fnd-public-header">
        <a className="fnd-public-mark" href="/">
          {page === 'digest' ? (
            <>
              Coalfields <span>Wire</span>
            </>
          ) : (
            <>
              Friday Night <span>Dynasty</span>
            </>
          )}
        </a>
        <nav className="fnd-public-nav" aria-label="Site">
          <a href="/" aria-current={undefined}>
            Home
          </a>
          <a href="/about" aria-current={page === 'about' ? 'page' : undefined}>
            About
          </a>
          <a href="/digest" aria-current={page === 'digest' ? 'page' : undefined}>
            WV Prep
          </a>
          <a href="/privacy" aria-current={page === 'privacy' ? 'page' : undefined}>
            Privacy
          </a>
        </nav>
      </header>

      <main className="fnd-public-main">
        {page === 'about' ? <AboutArticle /> : page === 'digest' ? <DigestArticle /> : <PrivacyArticle />}
      </main>

      <footer className="fnd-public-footer">
        {page === 'digest' ? (
          <p>Coalfields Wire / Daily prep</p>
        ) : (
          <p>
            Questions: <a href={`mailto:${SUPPORT_CONTACT_EMAIL}`}>{SUPPORT_CONTACT_EMAIL}</a>
          </p>
        )}
        <nav aria-label="Site">
          <a href="/">Home</a>
          <a href="/about">About</a>
          <a href="/digest">WV Prep</a>
          <a href="/privacy">Privacy</a>
        </nav>
      </footer>
    </div>
  )
}

function AboutArticle() {
  return (
    <article>
      <p className="fnd-public-kicker">The game</p>
      <h1>About Friday Night Dynasty</h1>
      <p className="fnd-public-lead">
        Friday Night Dynasty is a browser game about running a high school football program. You
        pick a school, coach the roster, play the season, and come back the next year with whoever
        is still on the team.
      </p>

      <section>
        <h2>A season</h2>
        <p>
          You start by choosing a state and a classification. Each school has a roster, a schedule,
          and a place in that state&apos;s field. The year moves one week at a time. You can play
          the games yourself or let the sim run them. Wins, losses, and point differential decide
          who reaches the playoffs.
        </p>
      </section>

      <section>
        <h2>On Friday night</h2>
        <p>
          A game is play by play. You call the offense, the defense reacts, and the scoreboard
          updates from the field. Stats follow the players: passing, rushing, tackles, and the rest
          of a normal box score. The season record is the result of those nights, not a number you
          type in.
        </p>
      </section>

      <section>
        <h2>After the season</h2>
        <p>
          Seniors leave. Younger players develop. New players arrive. Facilities, community, and
          how the last season went all sit under the program you are building. The next schedule is
          a new year with the roster you have left.
        </p>
      </section>

      <section>
        <h2>Leagues</h2>
        <p>
          You can play a dynasty on your own. You can also join a multiplayer league, where each
          coach runs one school and a commissioner advances the weeks for everyone.
        </p>
      </section>

      <section>
        <h2>A fictional sim</h2>
        <p>
          The schools in Friday Night Dynasty are a fictional setting for a game. Names, nicknames,
          towns, and rivalries are not a claim that any real school, district, or athletic
          association runs, endorses, or is connected to this game.
        </p>
      </section>

      <section>
        <h2>Available for purchase</h2>
        <p>
          Thank you for playing this season. The game is available for purchase. If you want access,
          email <a href="mailto:mxlilly@gmail.com">Mxlilly@gmail.com</a>. FND 27 has been announced,
          with updates coming soon. The privacy policy explains
          what the site collects and how advertising cookies work.
        </p>
      </section>
    </article>
  )
}

function DigestArticle() {
  const [digest, setDigest] = useState<PrepDigestPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    fetch(`${PUBLIC_API_BASE}/prep-digest`, { headers: { Accept: 'application/json' } })
      .then(async (response) => {
        if (!response.ok) {
          const text = await response.text()
          throw new Error(text || `Prep digest failed (${response.status})`)
        }
        return response.json() as Promise<PrepDigestPayload>
      })
      .then((payload) => {
        if (!cancelled) setDigest(payload)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Could not load the prep digest.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [])

  const coalfieldsItems = digest?.items.filter((item) => item.is_coalfields) ?? []
  const otherItems = digest?.items.filter((item) => !item.is_coalfields) ?? []
  const basketballRows = digest?.basketball?.score_rows?.length
    ? digest.basketball.score_rows
    : digest?.basketball?.spotlight_rows ?? []

  return (
    <article className="fnd-digest">
      <p className="fnd-public-kicker">Coalfields Wire</p>
      <h1>Daily prep digest</h1>
      <p className="fnd-public-lead">
        West Virginia prep stories from the last 12 days, pulled into one board and marked when
        coalfields names show up. Some Facebook pages still need a human check. That sounds so
        stupid, right? It is. Facebook makes it that way.
      </p>

      <section className="fnd-digest-hero-card">
        <h2>Read it fast. Chase what matters.</h2>
        <p>
          The API reuses a pull for 10 minutes, so reloads do not hammer small-town news sites.
          Open the links, verify the Facebook list by hand, and keep the board moving.
        </p>
        {digest ? (
          <p className="fnd-digest-meta">
            Updated {formatDigestDate(digest.generated_at)} / {digest.items.length} stories /{' '}
            {digest.basketball?.scores_found ?? 0} scores / cache {digest.cache.status}
          </p>
        ) : null}
      </section>

      <section className="fnd-wire-section">
        <div className="fnd-wire-section-head">
          <h2>Basketball board</h2>
          {digest?.basketball?.through ? <span>Finals through {digest.basketball.through}</span> : null}
        </div>
        {digest?.basketball?.note ? <p className="fnd-wire-note">{digest.basketball.note}</p> : null}
        <div className="fnd-score-grid">
          {basketballRows.map((game) => (
            <BasketballRow key={`${game.date}-${game.time}-${game.away}-${game.home}`} game={game} />
          ))}
        </div>
        <ul className="fnd-digest-list fnd-digest-link-list fnd-wire-manual">
          {(digest?.basketball?.manual_checks ?? []).map((page) => (
            <li key={page.url}>
              <a href={page.url} target={page.url.startsWith('/') ? undefined : '_blank'} rel="noopener noreferrer">
                {page.name}
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section className="fnd-wire-section">
        <div className="fnd-wire-section-head">
          <h2>Coalfields hits</h2>
          <span>{coalfieldsItems.length} marked</span>
        </div>
        {loading ? <DigestState copy="Pulling the board now." /> : null}
        {error ? <DigestState copy={error} tone="error" /> : null}
        {!loading && !error && coalfieldsItems.length === 0 ? (
          <DigestState copy="No coalfields matches in the current 12-day pull. That is a note, not a failure." />
        ) : null}
        <div className="fnd-digest-feed">
          {coalfieldsItems.map((item) => (
            <DigestStory key={item.url} item={item} />
          ))}
        </div>
      </section>

      <section className="fnd-wire-section">
        <div className="fnd-wire-section-head">
          <h2>Statewide prep pull</h2>
          <span>{otherItems.length} more</span>
        </div>
        <div className="fnd-digest-feed">
          {otherItems.map((item) => (
            <DigestStory key={item.url} item={item} />
          ))}
        </div>
      </section>

      <section className="fnd-wire-section">
        <h2>Manual Facebook check</h2>
        <ul className="fnd-digest-list fnd-digest-link-list">
          {(digest?.manual_checks ?? []).map((page) => (
            <li key={page.url}>
              <a href={page.url} target="_blank" rel="noopener noreferrer">
                {page.name}
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section className="fnd-wire-section">
        <h2>Sources</h2>
        <ul className="fnd-digest-list fnd-digest-link-list">
          {(digest?.sources ?? []).map((source) => (
            <li key={source.feed_url}>
              <a href={source.url} target="_blank" rel="noopener noreferrer">
                {source.name}
              </a>{' '}
              <span>
                {source.status === 'ok'
                  ? `${source.items_found} recent`
                  : `needs check${source.error ? `: ${source.error}` : ''}`}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </article>
  )
}

function BasketballRow({ game }: { game: PrepBasketballGame }) {
  const score = game.score ?? 'check'
  return (
    <article className={game.score ? 'fnd-score-row fnd-score-row--final' : 'fnd-score-row'}>
      <div>
        <p>
          {formatDigestDateOnly(game.date)} / {game.time}
        </p>
        <h3>
          {game.away} <span>at</span> {game.home}
        </h3>
      </div>
      <strong>{score}</strong>
      {game.coalfields_matches.length ? (
        <div className="fnd-digest-tags">
          {game.coalfields_matches.map((match) => (
            <span key={match}>{match}</span>
          ))}
        </div>
      ) : null}
      {game.box_score ? (
        <a href={game.box_score} target="_blank" rel="noopener noreferrer">
          Box
        </a>
      ) : null}
    </article>
  )
}

function DigestStory({ item }: { item: PrepDigestItem }) {
  return (
    <article className={item.is_coalfields ? 'fnd-digest-card fnd-digest-card--hit' : 'fnd-digest-card'}>
      <p>
        {item.source} / {formatDigestDate(item.published)}
      </p>
      <h3>
        <a href={item.url} target="_blank" rel="noopener noreferrer">
          {item.title}
        </a>
      </h3>
      {item.summary ? <span>{item.summary}</span> : null}
      {item.coalfields_matches.length ? (
        <div className="fnd-digest-tags">
          {item.coalfields_matches.map((match) => (
            <span key={match}>{match}</span>
          ))}
        </div>
      ) : null}
    </article>
  )
}

function DigestState({ copy, tone = 'muted' }: { copy: string; tone?: 'muted' | 'error' }) {
  return <p className={tone === 'error' ? 'fnd-digest-state fnd-digest-state--error' : 'fnd-digest-state'}>{copy}</p>
}

function formatDigestDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)
}

function formatDigestDateOnly(value: string): string {
  const date = new Date(`${value}T12:00:00-05:00`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
  }).format(date)
}

function PrivacyArticle() {
  return (
    <article className="fnd-public-legal">
      <p className="fnd-public-kicker">Your information</p>
      <h1>Privacy Policy</h1>
      <LegalDocumentBody document={PRIVACY_POLICY} />
    </article>
  )
}
