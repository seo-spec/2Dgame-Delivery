# 역·버스·보행자·매점 자산

앞모습 보행 시트 v1은 보존용이며 현재 보행자는 [pedestrian-v2-generation.md](pedestrian-v2-generation.md)의 방향별 v2를 사용한다.

built-in image_gen으로 4개 자산을 개별 생성했다. transparent_background=true.
원본 PNG는 보존하고 초기화 축소/프레임 기준만 frames.json에 기록했다.
원본 크기·알파 외곽·파일 바이트는 asset-info.json에 있다. 픽셀 편집은 하지 않았다.

## market_station_v1.png 최종 프롬프트

Use case: stylized-concept. ONE complete game asset: small urban railway station seen from strict overhead orthographic top-down roof plan for a 2D pixel-art Korean delivery city. Wide horizontal footprint about 2:1. Fully opaque aged red-brick and gray concrete station, dark blue-gray platform canopy, cream trim and simple round clock above SOUTH bottom central entrance. At NORTH top edge include one short horizontal railway track and platform as part of this single rectangular station asset. Front entrance centered bottom, shallow facade only, no isometric perspective. Crisp coarse pixel clusters, limited palette, warm upper-left light, no blur or gradients. Standalone transparent background outside entire station; no people, no trains, no vehicles, no scenery, no readable words or logos. Uniform narrow transparent margin, intended screen footprint 560x320 px. Fits slate-gray industrial market district, clearly recognizable station rather than generic house.

## city_bus_v1.png 최종 프롬프트

ONE pixel art city bus vehicle sprite, exact overhead orthographic top view, long bus nose points UP. Muted blue and cream city bus with large dark front windshield at TOP, rectangular pale roof with two rooftop vents, dark side windows visible as thin edges, red tail lights at BOTTOM. Entire bus with wheels and mirrors, opaque bus and transparent background, no text or route numbers, no ground plane, no people or scene. Crisp coarse pixel clusters, limited palette, no blur, no gradients, upper-left light. Vehicle long slender ratio about 1:2.5, intended on-screen 38x96 px. Matching 2D Korean urban delivery game. Narrow even transparent margin.

## pedestrians_walk_v1.png 최종 프롬프트

ONE production pixel art walking pedestrian SPRITE SHEET for a 2D top-down urban delivery game. Exact regular grid FOUR columns and TWO rows, eight equal square cells, no gaps between cells. Each cell one full-body small top-down three-quarter pedestrian facing SOUTH/down, identical scale and baseline centered in cell with generous alpha margin. Row 1: male commuter short dark hair mustard jacket dark pants, four walk cycle poses left foot forward, neutral, right foot forward, neutral. Row 2: female commuter dark hair teal jacket dark pants, same four walking poses. Consistent body identity per row, no shadows or ground. Transparent background, no text, no labels, no grid lines, no extra people. Crisp coarse pixel art clusters, limited slate/cream/mustard/teal palette. Intended each person displayed about 28x44px. Canvas must be a wide 2:1 rectangle, exact four-by-two equal cells.

## station_kiosk_v1.png 최종 프롬프트

ONE compact sidewalk market kiosk game sprite in strict overhead top-down roof plan for pixel art Korean city delivery game. Small square stall with mustard and cream striped canopy, a narrow red-brown counter along SOUTH bottom, a few tiny crate shapes tucked within footprint, no text. Fully opaque objects and transparent outside background. Crisp chunky low-resolution pixel clusters, limited warm charcoal mustard terracotta palette, upper-left lighting, no blur, no gradient, no isometric perspective, no people, no pavement or background. Intended screen size 104x96px, entire object including tiny attached shadow inside uniform narrow alpha margin. Looks like a station plaza snack/news kiosk, not a whole building.

## 초기화 기준

- 역: 알파 외곽의 종횡비를 유지해 560×320 텍스처 안에 맞춘다.
- 매점: 종횡비를 유지해 104×96 안에 맞춘다.
- 보행 시트: 전체 4×2 그리드를 256×128로 준비하고 64×64 셀을 공유한다.
- 버스: 차선에서 읽히는 차체 폭을 위해 원본 외곽을 64×160에 정규화하고 38×96으로 표시한다.
  원본 PNG의 종횡비와 출력 차체의 종횡비에는 차이가 있다.
