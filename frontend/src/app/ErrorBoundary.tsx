import { Component, type ReactNode } from "react";

type ErrorBoundaryProps = {
  children: ReactNode;
  /** Shown instead of `children` after one of them throws. */
  fallback: ReactNode;
  /** A new value shows `children` again, e.g. the address after the user opens another page. */
  resetKey?: string;
};

// React has no hook that catches render errors, so this one component is a class.
/** Shows `fallback` instead of a blank screen when a component below it crashes. */
export class ErrorBoundary extends Component<ErrorBoundaryProps, { hasError: boolean }> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidUpdate(previous: ErrorBoundaryProps) {
    if (this.state.hasError && previous.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false });
    }
  }

  render() {
    return this.state.hasError ? this.props.fallback : this.props.children;
  }
}
