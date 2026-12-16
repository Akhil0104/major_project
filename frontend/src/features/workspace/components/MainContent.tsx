import type { ReactNode } from 'react'

export default function MainContent({ children }: { children: ReactNode }) {
  return (
    <main
      className="mx-auto w-full max-w-[1600px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8"
      id="main-content"
      tabIndex={-1}
    >
      {children}
    </main>
  )
}
