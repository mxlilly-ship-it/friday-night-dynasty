import { useEffect } from 'react'
import { LegalDocumentBody } from './LegalDocumentModal'
import { PRIVACY_POLICY, SUPPORT_CONTACT_EMAIL } from './legalContent'
import './PublicSitePage.css'

type Page = 'about' | 'privacy' | 'digest'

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
    title: 'Daily Prep Digest — Friday Night Dynasty',
    description:
      'Daily prep notes, matchup questions, recruiting watch, and board work from Friday Night Dynasty.',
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
    <div className="fnd-public">
      <header className="fnd-public-header">
        <a className="fnd-public-mark" href="/">
          Friday Night <span>Dynasty</span>
        </a>
        <nav className="fnd-public-nav" aria-label="Site">
          <a href="/" aria-current={undefined}>
            Home
          </a>
          <a href="/about" aria-current={page === 'about' ? 'page' : undefined}>
            About
          </a>
          <a href="/digest" aria-current={page === 'digest' ? 'page' : undefined}>
            Digest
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
        <p>
          Questions:{' '}
          <a href={`mailto:${SUPPORT_CONTACT_EMAIL}`}>{SUPPORT_CONTACT_EMAIL}</a>
        </p>
        <nav aria-label="Site">
          <a href="/">Home</a>
          <a href="/about">About</a>
          <a href="/digest">Digest</a>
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
  return (
    <article className="fnd-digest">
      <p className="fnd-public-kicker">Daily Prep Digest</p>
      <h1>Today&apos;s board, before the noise gets loud.</h1>
      <p className="fnd-public-lead">
        This is the quick-hit prep sheet: what matters, who is moving, and what has to be
        checked before the lights come on. No mystery. No filler. Do the work before everybody
        else starts yelling.
      </p>

      <section className="fnd-digest-hero-card">
        <h2>Read it in five minutes. Use it all night.</h2>
        <p>
          Open this before practice notes, radio hits, film reviews, or kickoff previews. It
          keeps the board honest and points you toward the questions that actually decide games.
        </p>
      </section>

      <section>
        <h2>The daily board</h2>
        <div className="fnd-digest-grid">
          <DigestCard
            label="First whistle"
            title="The offensive line checks tell the truth early."
            copy="If the front five survives the first two series without help, the whole play sheet opens up. If not, everybody in the stadium knows what comes next."
          />
          <DigestCard
            label="Practice note"
            title="Special teams reps are not optional today."
            copy="Hidden yards become loud yards on Friday. Punt protection, coverage lanes, hands team. Boring stuff until it wins the game."
          />
          <DigestCard
            label="Film queue"
            title="Watch the second-level fits, not just the tackles."
            copy="The box score will credit the finish. The digest is watching who made the gap wrong in the first place."
          />
        </div>
      </section>

      <section>
        <h2>Recruiting watch</h2>
        <div className="fnd-recruit-list">
          <RecruitNote
            name="Carter McClain"
            school="Riverside"
            classYear="2027"
            size="6-2, 205"
            traits="Long-strider with real downhill speed and the frame to grow into an every-down linebacker."
            work="Needs cleaner redirect angles when the ball cuts back behind him."
          />
          <RecruitNote
            name="Malik Benton"
            school="North Valley"
            classYear="2026"
            size="5-11, 175"
            traits="Loose hips, fast trigger, and enough burst to turn a bubble screen into a bad idea."
            work="Still has to prove he can stack physical releases snap after snap."
          />
          <RecruitNote
            name="Owen Harless"
            school="Elk Ridge"
            classYear="2028"
            size="6-4, 245"
            traits="Big young tackle prospect with reach, grip strength, and the mean streak coaches do not have to fake."
            work="Pad level climbs late in drives. That is normal. It still has to get fixed."
          />
        </div>
      </section>

      <section>
        <h2>Game watch</h2>
        <ul className="fnd-digest-list">
          <li>Can the favorite run the ball when the defense knows it is coming?</li>
          <li>Which QB handles third-and-long without chasing a hero throw?</li>
          <li>Does the underdog steal a possession with pressure, tempo, or a special teams swing?</li>
        </ul>
      </section>

      <section>
        <h2>Prep checklist</h2>
        <ul className="fnd-digest-list fnd-digest-checklist">
          <li>Update the board after morning attendance and injury notes.</li>
          <li>Clip two plays per featured recruit: one trait, one need-work rep.</li>
          <li>Confirm weather, field surface, kickoff time, and travel quirks.</li>
          <li>Write the one question each contender has to answer tonight.</li>
        </ul>
      </section>
    </article>
  )
}

function DigestCard({ label, title, copy }: { label: string; title: string; copy: string }) {
  return (
    <article className="fnd-digest-card">
      <p>{label}</p>
      <h3>{title}</h3>
      <span>{copy}</span>
    </article>
  )
}

function RecruitNote({
  name,
  school,
  classYear,
  size,
  traits,
  work,
}: {
  name: string
  school: string
  classYear: string
  size: string
  traits: string
  work: string
}) {
  return (
    <article className="fnd-recruit-note">
      <div>
        <h3>{name}</h3>
        <p>
          {school} / {classYear} / {size}
        </p>
      </div>
      <dl>
        <div>
          <dt>Traits</dt>
          <dd>{traits}</dd>
        </div>
        <div>
          <dt>Need-work note</dt>
          <dd>{work}</dd>
        </div>
      </dl>
    </article>
  )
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
