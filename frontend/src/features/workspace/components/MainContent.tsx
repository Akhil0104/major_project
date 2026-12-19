import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { RevealOnView } from '../../../components/MotionPrimitives'

export default function MainContent({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()

  return (
    <main
      className="mx-auto w-full max-w-[1600px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8"
      id="main-content"
      tabIndex={-1}
    >
      <RevealOnView key={pathname}>{children}</RevealOnView>
    </main>
  )
}
