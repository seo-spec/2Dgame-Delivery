# 2스테이지 추가 차량 자산

built-in image_gen으로 각각 생성했다. transparent_background=true.
원본 PNG는 이 폴더에 그대로 보존하며, 이미지 픽셀 편집은 하지 않았다.
frames.json은 알파 외곽의 종횡비를 유지해 초기화 시 32×64 텍스처로 준비하는 기준이다.
asset-info.json은 원본 크기·알파 외곽·파일 바이트를 기록한다.

## teal_sedan_v1.png 최종 프롬프트

Production game sprite ONE teal compact sedan passenger car, exact top-down overhead orthographic view, car nose points straight UP, centered vertical long axis, transparent outside background. For a Korean urban market alley 2D pixel art game. Muted teal paint, charcoal glass windshield and rear window, warm cream headlights at top and red taillights at bottom, small side mirrors. Crisp coarse pixel clusters, limited palette, no gradients or blur, same readable chunky style as a classic pixel delivery game, usable at 24x44 screen pixels. Show whole car including wheels/mirrors with narrow uniform transparent padding. No perspective, no ground plane, no road, no people, no text, no logo, no extra objects. Symmetric clean silhouette, fully opaque body, restrained upper-left highlight.

## cream_van_v1.png 최종 프롬프트

Production game sprite ONE cream-colored compact delivery panel van, exact top-down overhead orthographic view, front bumper points UP, centered vertical long axis, genuinely transparent outside background. Korean market alley 2D pixel art traffic vehicle. Boxy off-white cargo roof clearly distinct from sedan, mustard stripe along each side, dark charcoal front windshield, small side mirrors, cream headlights top and red taillights bottom. No lettering, no logos. Crisp coarse pixel art clusters, limited palette, restrained upper-left lighting, no gradients, no blur. Entire vehicle with wheels and mirrors, narrow uniform alpha padding. Intended screen size 26x50 pixels. No perspective, no road, no ground, no people, no extra objects; one opaque van only.

## yellow_taxi_v1.png 최종 프롬프트

ONE top-down orthographic yellow city taxi game sprite, front points straight UP, transparent outside background. Compact yellow sedan with charcoal windows, small rectangular roof taxi light without any letters, cream headlamps at top, red tail lamps bottom. Crisp chunky pixel art matching a 2D Korean market district delivery game, limited palette, no gradients or blur, upper-left light. Full vehicle including mirrors and wheels, narrow even padding. Intended visible size 38x72 pixels. No road, no ground, no people, no text, no logos. Symmetric overhead silhouette, opaque body.

## light_truck_v1.png 최종 프롬프트

ONE top-down orthographic small delivery pickup truck game sprite, vehicle front points straight UP, transparent outside background. Blue-gray compact cab with pale windshield at top, open red-brown cargo bed behind cab carrying two neatly secured tan parcels. Clearly a short light truck rather than sedan or bus. Full vehicle including wheels and mirrors with narrow even padding. Crisp chunky pixel art for a 2D Korean market district delivery game, restrained slate blue rust cream palette, no gradient or blur, upper-left light. Intended visible size 40x80 pixels. Opaque vehicle, no road or people, no text, no logo, no ground shadow outside vehicle.
