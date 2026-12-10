import { Config } from '@remotion/cli/config';

Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(92);
Config.setOverwriteOutput(true);
// Use ANGLE/Metal on macOS and ANGLE on Windows so Three.js & GLSL shaders render GPU-accelerated.
Config.setChromiumOpenGlRenderer('angle');
