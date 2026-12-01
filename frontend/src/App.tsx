import { useEffect, useState } from "react";
import JobDetailPage from "./JobDetailPage";
import JobListPage from "./JobListPage";

const JOB_ROUTE = /^#\/jobs\/(\d+)$/;

export default function App() {
  const [hash, setHash] = useState(window.location.hash);

  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const jobId = hash.match(JOB_ROUTE)?.[1];

  return (
    <main className="container">
      <header className="header">
        <h1>
          <a href="#/">CSV Analyzer</a>
        </h1>
        {jobId && <a href="#/">← ジョブ一覧へ戻る</a>}
      </header>
      {jobId ? <JobDetailPage key={jobId} id={Number(jobId)} /> : <JobListPage />}
    </main>
  );
}
