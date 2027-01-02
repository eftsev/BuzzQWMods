-- 5. Eliminator.
--    The host stands at DUM_SET_HOST_POS_OTE, next to the 4-player stage's last seat, among the
--    8-player risers; with 5-8 players he takes his usual spot (Host.RoundDummyNodes 'Default').
--    The goo reveal (eightPlayerCameras.OverTheEdgeAnimateIntroCamera) uses CAM_BZ9_OTE_INTRO_CAM_8PL,
--    which isn't in Quiz World's stage (Mix_Round_Cameras): the shot before it (the audience) stayed
--    on screen. With 5-8 players the reveal is the 4-player boom over the goo (fourPlayerCameras,
--    CAM_OTE_INTRO), which is.
--    Each fall is filmed by the falling character's own camera (CAMERA_OVERTHEEDGE_ELIMINATION_<CHAR>,
--    placed for the 4-player seats). With 5-8 players each fall gets one of three shots that suit
--    the 8-player stage, never the shot on screen just before (two falls in a row on the same shot
--    look like a jump back):
--      the two wide shots of the 8-player stage (CAMERA_OVERTHEEDGE_THROW1_8P / _THROW2_8P),
--      Eliminator's 8-player contestants shot (CAMERA_OVERTHEEDGE_QUESTION1_8P).
--    (0.4 also used Eliminator's riser shot, CameraAngles.OverTheEdgeAnimateReactionCamera: too close.)
local function oteShot(name, fov)
    return function()
        local studio, anim = Studio, ModelAnimation
        if type(studio) ~= 'table' or type(studio.SetCamera) ~= 'function' or type(anim) ~= 'table'
           or type(anim.StartAnimation) ~= 'function' then return false end
        studio.SetCamera(name)
        anim.StartAnimation(name, 'ANIMATION_' .. name)
        anim.StartAnimation(name .. '_CAMERA', fov)
        return true
    end
end
M.fallShots = {
    {camera = 'CAMERA_OVERTHEEDGE_THROW1_8P',
     show = oteShot('CAMERA_OVERTHEEDGE_THROW1_8P', 'ANIMATION_CAMERA_OVERTHEEDGE_THROW1_FOV_8P')},
    {camera = 'CAMERA_OVERTHEEDGE_THROW2_8P',
     show = oteShot('CAMERA_OVERTHEEDGE_THROW2_8P', 'ANIMATION_CAMERA_OVERTHEEDGE_THROW2_FOV_8P')},
    {camera = 'CAMERA_OVERTHEEDGE_QUESTION1_8P', show = function()
        local cams = eightPlayerCameras
        if type(cams) ~= 'table' or type(cams.OverTheEdgeAnimateQuestionCamera) ~= 'function' then return false end
        cams.OverTheEdgeAnimateQuestionCamera()
        return true
    end},
}
-- The fall shot for a contestant: random, but not the camera on screen now (M.lastCamera, kept by
-- the Studio.SetCamera hook) nor the last fall shot.
function M.fallCamera(contestant)
    local choices = {}
    for _, shot in ipairs(M.fallShots) do
        if shot.camera ~= M.lastCamera and shot.camera ~= M.lastFallShot then table.insert(choices, shot) end
    end
    local random = type(math) == 'table' and math.random
    while table.getn(choices) > 0 do
        local i = random and random(1, table.getn(choices)) or 1
        local shot = table.remove(choices, i)
        if shot.show(contestant) then
            M.lastFallShot = shot.camera
            M.lastCamera = shot.camera
            return true
        end
    end
    return false
end
local function installEliminator()
    local host = Host
    if type(host) == 'table' and not host.buzzEightPlayerHooked and type(host.SetToRoundPosition) == 'function' then
        local setToRoundPosition = host.SetToRoundPosition
        host.SetToRoundPosition = function(round, ...)
            if (round == 'Eliminator' or round == 'Eliminator_Single') and eight() then round = 'Default' end
            return setToRoundPosition(round, ...)
        end
        host.buzzEightPlayerHooked = true
    end
    local cams = eightPlayerCameras
    if type(cams) == 'table' and not cams.buzzEightPlayerIntroHooked
       and type(cams.OverTheEdgeAnimateIntroCamera) == 'function' then
        local intro = cams.OverTheEdgeAnimateIntroCamera
        cams.OverTheEdgeAnimateIntroCamera = function(...)
            local four = fourPlayerCameras
            if type(four) == 'table' and type(four.OverTheEdgeAnimateIntroCamera) == 'function' then
                return four.OverTheEdgeAnimateIntroCamera(...)
            end
            return intro(...)
        end
        cams.buzzEightPlayerIntroHooked = true
    end
    local angles = CameraAngles
    if type(angles) == 'table' and not angles.buzzEightPlayerHooked
       and type(angles.SetOverTheEdgeCustomThrowCamera) == 'function' and type(angles.OverTheEdgeCustomThrowCamera) == 'function' then
        local set, play = angles.SetOverTheEdgeCustomThrowCamera, angles.OverTheEdgeCustomThrowCamera
        angles.SetOverTheEdgeCustomThrowCamera = function(contestant, ...)
            M.fallShown = eight() and M.fallCamera(contestant)
            if M.fallShown then return end
            return set(contestant, ...)
        end
        angles.OverTheEdgeCustomThrowCamera = function(...)
            if eight() and M.fallShown then return end -- the shot chosen above keeps running
            return play(...)
        end
        angles.buzzEightPlayerHooked = true
    end
end
