import { Component, type ReactNode } from "react";

type Props = { children: ReactNode; instead: ReactNode };

/** If a part of the page breaks, show our own words in its place. */
export class ErrorBoundary extends Component<Props, { broken: boolean }> {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    return this.state.broken ? this.props.instead : this.props.children;
  }
}
