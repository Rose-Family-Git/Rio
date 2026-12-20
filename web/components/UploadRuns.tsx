"use client";

import Link from "next/link";
import { useState } from "react";
import type { FormEvent } from "react";
import { ApiError } from "@/lib/api";
import { uploadActivity, uploadResultLine, uploadRunHref } from "@/lib/upload-client";
import { ErrorText } from "./ErrorText";

const ACCEPT = ".fit,.gpx,.tcx,.zip,.gz";

/** A file from this browser. It does not ask for a hub connection. */
export function UploadRuns({ onUploaded }: { onUploaded?: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [href, setHref] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setResult("");
    setHref("");
    if (!file) {
      setError("Choose a file.");
      return;
    }
    setBusy(true);
    try {
      const saved = await uploadActivity(file);
      setResult(uploadResultLine(saved.stored, saved.duplicate));
      if (saved.stored > 0 || saved.duplicate > 0) setHref(uploadRunHref(saved));
      onUploaded?.();
    } catch (caught) {
      const message = caught instanceof ApiError ? caught.message : "The file could not be uploaded.";
      setError(message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(event) => void onSubmit(event)} noValidate>
      <label className="rio-stack" htmlFor="upload-activity">
        Activity file
        <input
          id="upload-activity"
          name="activity"
          type="file"
          accept={ACCEPT}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError("");
            setResult("");
            setHref("");
          }}
        />
      </label>
      <ErrorText>{error}</ErrorText>
      <button className="rio-primary" type="submit" disabled={busy}>
        Upload
      </button>
      {result ? (
        <p className="rio-settings-note" role="status">
          {result}
          {href ? (
            <>
              {" "}
              <Link href={href}>Open the uploaded run</Link>
            </>
          ) : null}
        </p>
      ) : null}
    </form>
  );
}
