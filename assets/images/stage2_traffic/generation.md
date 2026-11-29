# 2스테이지 추가 차량 자산

built-in image_gen으로 각각 생성했다. transparent_background=true.
원본 PNG는 이 폴더에 그대로 보존하며, 이미지 픽셀 편집은 하지 않았다.
frames.json은 알파 외곽의 종횡비를 유지해 초기화 시 32×64 텍스처로 준비하는 기준이다.
asset-info.json은 원본 크기·알파 외곽·파일 바이트를 기록한다.

## teal_sedan_v1.png 최종 프롬프트

Production game sprite ONE teal compact sedan passenger car, exact top-down overhead orthographic view, car nose points straight UP, centered vertical long axis, transparent outside background. For a Korean urban market alley 2D pixel art game. Muted teal paint, charcoal glass windshield and rear window, warm cream headlights at top and red taillights at bottom, small side mirrors. Crisp coarse pixel clusters, limited palette, no gradients or blur, same readable chunky style as a classic pixel delivery game, usable at 24x44 screen pixels. Show whole car including wheels/mirrors with narrow uniform transparent padding. No perspective, no ground plane, no road, no people, no text, no logo, no extra objects. Symmetric clean silhouette, fully opaque body, restrained upper-left highlight.

## cream_van_v1.png 최종 프롬프트

Production game sprite ONE cream-colored compact delivery panel van, exact top-down overhead orthographic view, front bumper points UP, centered vertical long axis, genuinely transparent outside background. Korean market alley 2D pixel art traffic vehicle. Boxy off-white cargo roof clearly distinct from sedan, mustard stripe along each side, dark charcoal front windshield, small side mirrors, cream headlights top and red taillights bottom. No lettering, no logos. Crisp coarse pixel art clusters, limited palette, restrained upper-left lighting, no gradients, no blur. Entire vehicle with wheels and mirrors, narrow uniform alpha padding. Intended screen size 26x50 pixels. No perspective, no road, no ground, no people, no extra objects; one opaque van only.
