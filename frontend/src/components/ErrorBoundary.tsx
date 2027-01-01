import { Component, type ReactNode } from "react";

/** Shows a message when a page crashes, instead of React removing everything on the screen.
 *  Given a `path`, it recovers when another page is opened. */
export class ErrorBoundary extends Component<{ path?: string; children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate(before: { path?: string; children: ReactNode }) {
    if (this.state.error && before.path !== this.props.path) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="notice bad" role="alert">
        <b>This page could not be shown.</b> Trading on the server is not affected.
        <div className="small">{String(this.state.error)}</div>
        <button style={{ marginTop: 8 }} onClick={() => window.location.reload()}>Reload</button>
      </div>
    );
  }
}
