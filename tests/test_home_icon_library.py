import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from momotalk_assistant.models import Scene
from momotalk_assistant.planner import Planner
from momotalk_assistant.vision import Detector,Frame,TemplateBank,read_image,write_image


ROOT = Path(__file__).resolve().parents[1]
ICON_STYLES = json.loads((ROOT / "assets/home_icons/manifest.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("profile",["jp","cn","tw"])
@pytest.mark.parametrize("variant", list(ICON_STYLES))
def test_every_language_profile_matches_every_shared_icon_style(profile,variant):
    detector=Detector(profile=profile)
    sprite=detector.home_icons.color_templates[variant]
    image=np.full((720,1280,3),(85,105,135),np.uint8)
    h,w=sprite.shape[:2]
    image[350:350+h,900:900+w]=sprite
    observation=detector.observe(Frame.from_image(image))
    assert observation.scene==Scene.HOME
    assert observation.meta["home_icon_variant"]==variant
    x,y=observation.targets["open_momo"].box.center
    assert abs(x-(900+w/2))<2 and abs(y-(350+h/2))<2


def test_new_shared_icon_entry_does_not_need_a_server_mapping_change(tmp_path):
    original=Detector().home_icons.color_templates["handset_3d"]
    sprite=cv2.flip(original,1)
    write_image(tmp_path/"additional.png",sprite)
    (tmp_path/"manifest.json").write_text(json.dumps({"additional_style":{"file":"additional.png","threshold":.83}}),encoding="utf-8")
    library=TemplateBank(tmp_path)
    image=np.full((720,1280,3),(85,105,135),np.uint8)
    h,w=sprite.shape[:2]; image[400:400+h,700:700+w]=sprite
    for profile in ["jp","cn","tw"]:
        observation=Detector(profile=profile,home_icons=library).observe(Frame.from_image(image))
        assert observation.scene==Scene.HOME
        assert observation.meta["home_icon_variant"]=="additional_style"


@pytest.mark.parametrize("other", ["handset_flat", "handset_voice"])
def test_two_different_shared_styles_at_separate_locations_are_ambiguous(other):
    detector=Detector()
    image=np.full((720,1280,3),(85,105,135),np.uint8)
    for x,name in [(300,"handset_3d"),(900,other)]:
        sprite=detector.home_icons.color_templates[name];h,w=sprite.shape[:2]
        image[350:350+h,x:x+w]=sprite
    assert "open_momo" not in detector.observe(Frame.from_image(image)).targets


@pytest.mark.parametrize("width", [960, 1280, 1920, 3840])
def test_voice_lobby_targets_the_phone_and_reads_its_badge(width):
    path = ROOT / "_analysis/jp_voice/live_6.png"
    if not path.is_file():
        pytest.skip("Local JP voice notification capture is not included")
    image = cv2.resize(read_image(path), (width, width * 9 // 16), interpolation=cv2.INTER_AREA)
    frame = Frame.from_image(image)
    observation = Detector().observe(frame)
    assert observation.meta["home_icon_variant"] == "handset_voice"
    assert observation.meta["home_unread"] is True
    action = Planner().propose(observation, 0)
    assert action.key == "open_momo"
    x, y = frame.device_point(action.target.box.center)
    # The peach is directly above and to the left of the voice bubble.
    assert 128 * width / 1280 <= x <= 141 * width / 1280
    assert 125 * width / 1280 <= y <= 139 * width / 1280


def test_voice_bubble_alone_is_not_an_unread_counter():
    detector = Detector()
    sprite = detector.home_icons.color_templates["handset_voice"]
    image = np.full((720, 1280, 3), (83, 98, 135), np.uint8)
    h, w = sprite.shape[:2]
    image[360:360+h, 830:830+w] = sprite
    obs = detector.observe(Frame.from_image(image))
    assert obs.meta["home_unread"] is False
    planner = Planner()
    assert planner.propose(obs, 0) is None
    assert planner.propose(obs, 1.1).kind == "done"
    assert "open_momo" not in detector.observe(Frame.from_image((image * .4).astype(np.uint8))).targets
