from typing import List, Optional, Sequence
from lxml import etree
from pptx.oxml.ns import qn

from models.schemas import AnimationTrigger, AnimationType, TransitionType

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_ATTRS = f'xmlns:p="{P_NS}" xmlns:a="{A_NS}"'


def _insert_slide_child(slide_elm, new_elm, tag_order_after: Sequence[str]):
    """
    Inserts an element into <p:sld> respecting strict OOXML child sequence:
    cSld -> clrMapOvr -> transition -> timing -> extLst
    """
    ext_lst = slide_elm.find(qn("p:extLst"))
    if ext_lst is not None:
        ext_lst.addprevious(new_elm)
        return
    slide_elm.append(new_elm)


def apply_slide_transition(slide, transition: TransitionType = "fade") -> None:
    """
    Applies a standard ECMA-376 PowerPoint slide transition to a slide.
    """
    if not transition or transition == "none":
        return

    sld = slide._element
    # Remove existing transition if any
    existing = sld.find(qn("p:transition"))
    if existing is not None:
        sld.remove(existing)

    inner_map = {
        "cover_slide": '<p:cover dir="l"/>',
        "reveal": '<p:pull dir="l"/>',
        "dissolve": "<p:dissolve/>",
        "fade": '<p:fade thruBlk="0"/>',
        "push": '<p:push dir="l"/>',
        "wipe": '<p:wipe dir="l"/>',
        "zoom": '<p:zoom dir="in"/>',
        "split": '<p:split orient="horz" dir="out"/>',
        "strips": '<p:strips dir="ld"/>',
    }
    inner_xml = inner_map.get(transition, '<p:cover dir="l"/>')
    xml = f'<p:transition {NS_ATTRS} spd="med">{inner_xml}</p:transition>'
    trans_elm = etree.fromstring(xml)

    # Ensure transition is placed before p:timing and p:extLst
    timing = sld.find(qn("p:timing"))
    if timing is not None:
        timing.addprevious(trans_elm)
        return
    _insert_slide_child(sld, trans_elm, ("p:cSld", "p:clrMapOvr"))


def _build_effect_xml(
    spid: int,
    animation: AnimationType,
    node_type: str,
    delay_ms: int,
    id_counter: List[int],
    role: str = "default",
) -> str:
    """
    Builds a single valid <p:par> entrance effect block for one shape ID.
    """

    def next_id() -> int:
        val = id_counter[0]
        id_counter[0] += 1
        return val

    eff_id = next_id()
    set_id = next_id()

    if animation == "cascade_axis" and role == "axis":
        # Draw spine/axis smoothly from left to right
        preset_id, preset_subtype = "22", "8"
        wipe_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="wipe(right)">
              <p:cBhvr>
                <p:cTn id="{wipe_id}" dur="560"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
        """
    elif animation == "cascade_axis":
        # Milestones & content bloom smoothly along the flow axis
        preset_id, preset_subtype = "2", "4"
        fade_id = next_id()
        move_id = next_id()
        scale_id = next_id()
        start_y = "#ppt_y-0.030" if role == "top" else "#ppt_y+0.030"
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="360"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:anim calcmode="lin" valueType="num">
              <p:cBhvr additive="base">
                <p:cTn id="{move_id}" dur="440" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>ppt_y</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:tavLst>
                <p:tav tm="0"><p:val><p:strVal val="{start_y}"/></p:val></p:tav>
                <p:tav tm="100000"><p:val><p:strVal val="#ppt_y"/></p:val></p:tav>
              </p:tavLst>
            </p:anim>
            <p:animScale>
              <p:cBhvr>
                <p:cTn id="{scale_id}" dur="420" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
              <p:from x="93000" y="93000"/>
              <p:to x="100000" y="100000"/>
            </p:animScale>
        """
    elif animation == "stagger_slide":
        # Logical left-to-right directional glide matching reading / chronological order
        preset_id, preset_subtype = "2", "8"
        fade_id = next_id()
        move_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="380"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:anim calcmode="lin" valueType="num">
              <p:cBhvr additive="base">
                <p:cTn id="{move_id}" dur="440" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>ppt_x</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:tavLst>
                <p:tav tm="0"><p:val><p:strVal val="#ppt_x-0.042"/></p:val></p:tav>
                <p:tav tm="100000"><p:val><p:strVal val="#ppt_x"/></p:val></p:tav>
              </p:tavLst>
            </p:anim>
        """
    elif animation == "pop_spring":
        preset_id, preset_subtype = "53", "0"
        fade_id = next_id()
        scale_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="320"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:animScale>
              <p:cBhvr>
                <p:cTn id="{scale_id}" dur="460" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
              <p:from x="84000" y="84000"/>
              <p:to x="100000" y="100000"/>
            </p:animScale>
        """
    elif animation == "blur_reveal":
        # Keynote focus reveal: smooth dissolve + subtle upward settle
        preset_id, preset_subtype = "10", "0"
        fade_id = next_id()
        move_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="440"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:anim calcmode="lin" valueType="num">
              <p:cBhvr additive="base">
                <p:cTn id="{move_id}" dur="440" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>ppt_y</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:tavLst>
                <p:tav tm="0"><p:val><p:strVal val="#ppt_y+0.022"/></p:val></p:tav>
                <p:tav tm="100000"><p:val><p:strVal val="#ppt_y"/></p:val></p:tav>
              </p:tavLst>
            </p:anim>
        """
    elif animation == "fly_in":
        preset_id, preset_subtype = "2", "4"
        fade_id = next_id()
        move_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="420"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:anim calcmode="lin" valueType="num">
              <p:cBhvr additive="base">
                <p:cTn id="{move_id}" dur="460" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>ppt_y</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:tavLst>
                <p:tav tm="0"><p:val><p:strVal val="#ppt_y+0.045"/></p:val></p:tav>
                <p:tav tm="100000"><p:val><p:strVal val="#ppt_y"/></p:val></p:tav>
              </p:tavLst>
            </p:anim>
        """
    elif animation == "wipe_in":
        preset_id, preset_subtype = "22", "4"
        wipe_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="wipe(up)">
              <p:cBhvr>
                <p:cTn id="{wipe_id}" dur="480"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
        """
    elif animation == "zoom_in":
        preset_id, preset_subtype = "53", "0"
        fade_id = next_id()
        scale_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="380"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
            <p:animScale>
              <p:cBhvr>
                <p:cTn id="{scale_id}" dur="420" decel="100000" fill="hold"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
              <p:from x="88000" y="88000"/>
              <p:to x="100000" y="100000"/>
            </p:animScale>
        """
    else:  # fade_in
        preset_id, preset_subtype = "10", "0"
        fade_id = next_id()
        behaviors = f"""
            <p:set>
              <p:cBhvr>
                <p:cTn id="{set_id}" dur="1" fill="hold">
                  <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                </p:cTn>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
                <p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>
              </p:cBhvr>
              <p:to><p:strVal val="visible"/></p:to>
            </p:set>
            <p:animEffect transition="in" filter="fade">
              <p:cBhvr>
                <p:cTn id="{fade_id}" dur="460"/>
                <p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>
              </p:cBhvr>
            </p:animEffect>
        """

    return f"""
        <p:par>
          <p:cTn id="{eff_id}" presetID="{preset_id}" presetClass="entr" presetSubtype="{preset_subtype}" fill="hold" nodeType="{node_type}">
            <p:stCondLst><p:cond delay="{delay_ms}"/></p:stCondLst>
            <p:childTnLst>
              {behaviors}
            </p:childTnLst>
          </p:cTn>
        </p:par>
    """


def apply_entrance_animations(
    slide,
    shape_groups: List[List[int]],
    animation: AnimationType = "stagger_slide",
    trigger: AnimationTrigger = "auto",
    group_roles: Optional[Sequence[str]] = None,
) -> None:
    """
    Adds valid OOXML entrance animations to groups of shape IDs on a slide.
    - shape_groups: ordered list of logical groups (e.g. [ [header_id, summary_id], [card1_bg, card1_txt], [card2_bg, card2_txt] ])
    - trigger='auto': smooth staggered cascade automatically on slide enter.
    - trigger='on_click': first group (slide title/header) enters automatically, subsequent groups reveal on click.
    - group_roles: optional per-group role hints ('axis', 'top', 'bottom', 'default') for cascade_axis choreography.
    """
    if not animation or animation == "none":
        return

    # Inspect actual shapes on the slide so every spid exists and bldP only targets <p:sp> text shapes
    sld = slide._element
    sp_tree = sld.find(f".//{qn('p:spTree')}")
    valid_spids = {}
    if sp_tree is not None:
        for child in sp_tree:
            tag_local = etree.QName(child).localname
            cnv = child.find(f".//{qn('p:cNvPr')}")
            if cnv is not None and cnv.get("id"):
                try:
                    valid_spids[int(cnv.get("id"))] = tag_local
                except ValueError:
                    pass

    # Filter out empty groups, nonexistent IDs, and deduplicate shape IDs while preserving order
    seen = set()
    ordered_spids: List[int] = []
    cleaned_groups: List[List[int]] = []
    cleaned_roles: List[str] = []
    for raw_idx, grp in enumerate(shape_groups):
        unique = []
        for spid in grp:
            if spid not in seen and (not valid_spids or spid in valid_spids):
                seen.add(spid)
                ordered_spids.append(spid)
                unique.append(spid)
        if unique:
            cleaned_groups.append(unique)
            role = (
                group_roles[raw_idx]
                if group_roles is not None and raw_idx < len(group_roles)
                else "default"
            )
            cleaned_roles.append(role)

    if not cleaned_groups:
        return

    existing = sld.find(qn("p:timing"))
    if existing is not None:
        sld.remove(existing)

    id_counter = [3]

    def next_id() -> int:
        val = id_counter[0]
        id_counter[0] += 1
        return val

    step_nodes_xml: List[str] = []
    bld_items_xml: List[str] = []

    # Only standard <p:sp> shapes should receive <p:bldP>; groups (<p:grpSp>) and
    # charts/tables (<p:graphicFrame>) animate cleanly via <p:spTgt spid="..."/> directly.
    for spid in ordered_spids:
        if valid_spids.get(spid, "sp") == "sp":
            bld_items_xml.append(f'<p:bldP spid="{spid}" grpId="0"/>')

    if trigger == "auto":
        # Single auto-start sequence on slide load with graceful stagger between groups
        outer_id = next_id()
        inner_id = next_id()
        effects_xml = []
        for g_idx, grp in enumerate(cleaned_groups):
            delay_ms = g_idx * 140
            g_role = cleaned_roles[g_idx] if g_idx < len(cleaned_roles) else "default"
            for s_idx, spid in enumerate(grp):
                nt = "withEffect"
                effects_xml.append(
                    _build_effect_xml(
                        spid=spid,
                        animation=animation,
                        node_type=nt,
                        delay_ms=delay_ms + (s_idx * 25),
                        id_counter=id_counter,
                        role=g_role,
                    )
                )
        step_nodes_xml.append(
            f"""
            <p:par>
              <p:cTn id="{outer_id}" fill="hold">
                <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                <p:childTnLst>
                  <p:par>
                    <p:cTn id="{inner_id}" fill="hold">
                      <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                      <p:childTnLst>
                        {''.join(effects_xml)}
                      </p:childTnLst>
                    </p:cTn>
                  </p:par>
                </p:childTnLst>
              </p:cTn>
            </p:par>
            """
        )
    else:
        # First group enters automatically; each subsequent group enters on click
        for g_idx, grp in enumerate(cleaned_groups):
            outer_id = next_id()
            inner_id = next_id()
            g_role = cleaned_roles[g_idx] if g_idx < len(cleaned_roles) else "default"
            is_auto_header = g_idx == 0 or g_role == "axis"
            st_delay = "0" if is_auto_header else "indefinite"
            effects_xml = []
            for s_idx, spid in enumerate(grp):
                nt = "withEffect" if (is_auto_header or s_idx > 0) else "clickEffect"
                effects_xml.append(
                    _build_effect_xml(
                        spid=spid,
                        animation=animation,
                        node_type=nt,
                        delay_ms=s_idx * 30,
                        id_counter=id_counter,
                        role=g_role,
                    )
                )
            step_nodes_xml.append(
                f"""
                <p:par>
                  <p:cTn id="{outer_id}" fill="hold">
                    <p:stCondLst><p:cond delay="{st_delay}"/></p:stCondLst>
                    <p:childTnLst>
                      <p:par>
                        <p:cTn id="{inner_id}" fill="hold">
                          <p:stCondLst><p:cond delay="0"/></p:stCondLst>
                          <p:childTnLst>
                            {''.join(effects_xml)}
                          </p:childTnLst>
                        </p:cTn>
                      </p:par>
                    </p:childTnLst>
                  </p:cTn>
                </p:par>
                """
            )

    bld_lst_xml = f"<p:bldLst>{''.join(bld_items_xml)}</p:bldLst>" if bld_items_xml else ""
    timing_xml = f"""
    <p:timing {NS_ATTRS}>
      <p:tnLst>
        <p:par>
          <p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">
            <p:childTnLst>
              <p:seq concurrent="1" nextAc="seek">
                <p:cTn id="2" dur="indefinite" nodeType="mainSeq">
                  <p:childTnLst>
                    {''.join(step_nodes_xml)}
                  </p:childTnLst>
                </p:cTn>
                <p:prevCondLst>
                  <p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>
                </p:prevCondLst>
                <p:nextCondLst>
                  <p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond>
                </p:nextCondLst>
              </p:seq>
            </p:childTnLst>
          </p:cTn>
        </p:par>
      </p:tnLst>
      {bld_lst_xml}
    </p:timing>
    """
    timing_elm = etree.fromstring(timing_xml)
    _insert_slide_child(sld, timing_elm, ("p:cSld", "p:clrMapOvr", "p:transition"))
