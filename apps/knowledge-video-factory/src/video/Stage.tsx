import React, {createContext, useContext} from "react";
import {AbsoluteFill, Img, Sequence, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import {Video} from "@remotion/media";
import type {PreparedScene, Shot} from "./types";

export type MotionProps = {
  scene: PreparedScene;
  shot: Shot;
  frame: number;
  shotFrame: number;
  programFrame: number;
  fps: number;
  width: number;
  height: number;
};

export const MotionContext = createContext<React.ComponentType<MotionProps> | null>(null);

export function Stage({scene, layerOnly}: {scene: PreparedScene; layerOnly?: boolean}) {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const Motion = useContext(MotionContext);
  const shot = scene.shots?.find(s => frame >= s.from && frame < s.from + s.durationInFrames);
  if (!shot || (shot.kind === "motion" && !Motion)) throw new Error("缺少镜头或 motion.tsx");
  const layer = Motion && (shot.kind === "motion" || scene.visual.overlay === true) &&
    <Motion {...{scene, shot, frame, fps, width, height}} shotFrame={frame-shot.from} programFrame={frame+scene.from}/>;
  if (layerOnly) return layer || null;
  const caption = scene.captions.find(c => frame >= c.startFrame && frame < c.endFrame);
  return <AbsoluteFill style={{background: "#101114", color: "white", overflow: "hidden"}}>
    {scene.shots?.map(s => s.src && (
      <Sequence key={s.id} from={s.from} durationInFrames={s.durationInFrames}>
        {s.kind === "image"
          ? <Img src={staticFile(s.src)} style={{width, height, objectFit:s.fit}}/>
          : <Video muted src={staticFile(s.src)} trimBefore={s.trimBefore} objectFit={s.fit} style={{width, height}}/>}
      </Sequence>
    ))}
    {layer}
    {shot.role === "generated" && <div style={{position:"absolute", top:"5%", left:"6%", background:"#000a",
      fontSize: Math.round(Math.min(width,height)*0.028), padding: "0.25em 0.5em"}}>AI 生成</div>}
    {caption && scene.visual.burnCaptions !== false &&
      <div style={{position:"absolute", bottom:"12%", left:"7%", right:"7%", textAlign:"center", whiteSpace:"pre-line",
        fontWeight:700, fontSize: Math.round(Math.min(width,height)*0.044), lineHeight:1.36, textShadow:"0 2px 7px #000"}}>
        <span style={{background:"rgba(0,0,0,0.68)", padding:"0.06em 0.25em", boxDecorationBreak:"clone"}}>{caption.text}</span>
      </div>}
  </AbsoluteFill>;
}
