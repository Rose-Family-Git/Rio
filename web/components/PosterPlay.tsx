"use client";

import { useRef, useState } from "react";
import { FOCUS_CLIP_POSTER, FOCUS_CLIP_SRC, focusClipReady } from "@/lib/focus-clip";

type Props = {
  label: string;
};

/** Poster first. Play starts the same-origin clip in place. It does not autoplay. */
export function PosterPlay({ label }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);

  if (!focusClipReady()) return null;

  function play() {
    const video = videoRef.current;
    if (!video) return;
    setPlaying(true);
    void video.play();
  }

  return (
    <div className="rio-poster-play" data-testid="focus-clip">
      <video
        ref={videoRef}
        poster={FOCUS_CLIP_POSTER}
        src={FOCUS_CLIP_SRC}
        playsInline
        muted
        preload="none"
        controls={playing}
        aria-label={label}
      />
      {playing ? null : (
        <button type="button" className="rio-poster-play-btn" onClick={play}>
          Play
        </button>
      )}
    </div>
  );
}
