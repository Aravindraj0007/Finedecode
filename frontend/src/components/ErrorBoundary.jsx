import { Component } from 'react'

/** Last-resort fallback so a rendering bug shows a friendly page instead of a blank screen. */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { failed: false }
  }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error, info) {
    console.error('FinDecode crashed while rendering', error, info?.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="crash" role="alert">
        <h1>Something went wrong</h1>
        <p>The page ran into a problem. Reloading usually fixes it.</p>
        <button type="button" className="primary-button" onClick={() => window.location.reload()}>Reload</button>
      </main>
    )
  }
}
