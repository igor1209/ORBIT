import { isRouteErrorResponse, Link, useRouteError } from "react-router";
import { Button } from "../components/ui/Button";
import { useTitle } from "../lib/useTitle";

export function NotFound() {
  useTitle("Not found");
  return <Message title="Page not found" body="The address does not match any page in ORBIT." />;
}

export function RouteError() {
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFound />;
  console.error(error); // surfaced, never swallowed
  return (
    <Message
      title="This page failed to render"
      body="An unexpected error occurred. Reload the page; if it persists, check the browser console."
    />
  );
}

function Message({ title, body }: { title: string; body: string }) {
  return (
    <div className="grid min-h-[60dvh] place-items-center px-6">
      <div className="max-w-sm text-center">
        <h1 className="text-xl font-semibold">{title}</h1>
        <p className="mt-2 text-base text-fg-muted">{body}</p>
        <Link to="/" className="mt-6 inline-block">
          <Button tabIndex={-1}>Go to overview</Button>
        </Link>
      </div>
    </div>
  );
}
