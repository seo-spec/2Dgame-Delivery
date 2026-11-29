# 2스테이지 시장 골목 자산

제작 도구: built-in image_gen, transparent_background=true. 새 이미지 생성이며
기존 게임 이미지는 편집/대체하지 않았다. 생성 PNG를 이 폴더에 복사해 보존했다.
알파 외곽·파일 크기는 asset-info.json, 초기화 축소/여백 기준은 frames.json에 기록한다.

## depot_rust_v1.png 최종 프롬프트

Use case: stylized-concept. Production game sprite: ONE compact parcel delivery warehouse building for a 2D top-down pixel art Korean back-alley delivery game, transparent background. Strict overhead orthographic roof-plan view, square rectangular footprint, front entrance centered at SOUTH/bottom edge. Rust red corrugated metal roof, dusty slate gray concrete perimeter, small ochre loading canopy and closed gray roller door at bottom, two rooftop vents and small pipes. A small parcel emblem ONLY, no words, no text, no people, no cars, no ground plane. Entire building fits within central 86% of square canvas, minimal uniform transparent padding. Roof must be fully opaque with no holes. Low-resolution crisp hand-placed pixel clusters and limited palette, no gradients, no blur, no isometric perspective, no tall visible facade. Light from upper left and short lower-right attached shadow, usable at 280px screen width, approximate 2px pixel clusters. Distinct gritty market district feeling rather than green suburban tiled-roof houses.

## market_slate_v1.png 최종 프롬프트

Use case stylized-concept. Production game sprite ONE small Korean alley market shop building, transparent background, strict top-down orthographic roof plan, entrance at bottom center. Rectangular compact building. Dusty dark slate blue flat roof with two chunky beige air conditioning units and square service hatch, rough terracotta brick perimeter, wide ochre yellow and cream striped short awning over SOUTH bottom entrance. Only a very shallow visible front edge, NOT isometric and NOT front elevation. Entire opaque roof with no transparent holes; outside alpha transparent. No text, no people, no cars, no environment. Pixel art low resolution limited palette hard-edged clusters, avoid gradients and blur, upper-left lighting and short attached shadow. Distinct aged industrial market district, utilitarian compact footprint, intended screen display 260x240 px with roughly 2px pixel clusters. Fit within middle 86% canvas and give regular transparent margin.

## apartment_brick_v1.png 최종 프롬프트

Use case stylized-concept. ONE 2D top-down pixel art sprite of an old compact Korean market-district apartment/workshop building. Strict overhead orthographic roof-plan, rectangular mostly square footprint, entire opaque slate-gray concrete flat roof. Three small clustered rooftop water tanks and a cream utility room offset upper-left, rust-colored piping. Dark burgundy brick border walls, a tiny dusty cyan door centered on SOUTH bottom edge with two pale concrete doorstep pixels. Very short shallow front wall, no isometric perspective. Transparent outside background, no ground plane, no people, no text or letters, no vehicles. Fit within central 86% square canvas with transparent padding. Crisp low-resolution pixel clusters, few shading levels, upper-left lighting, short attached shadow lower-right. Intended screen size 250x250 px, texture detail restrained rather than noisy. Distinct dense urban back-alley district rather than suburban houses, muted charcoal slate and burgundy with warm cream accents. No transparent holes in roof.
