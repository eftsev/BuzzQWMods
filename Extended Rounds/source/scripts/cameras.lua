local function installCameras()
    if type(Studio) == 'table' and type(Studio.SetCamera) == 'function' and Studio.SetCamera ~= M.studioSetCamera then
        M.setCamera = Studio.SetCamera
        M.studioSetCamera = function(camera, ...)
            if M.stealLock and eight() and not (type(camera) == 'string' and string.find(camera, M.stealShotPattern)) then
                return
            end
            M.lastCamera = camera
            if camera == 'CAMERA_PASSTHEBOMB' and eight() and bombSeat() and seatShot(bombSeat(), M.startAnimation) then
                return
            end
            -- Pie Fight's throw shots follow the pie from the host's 4-player throwing spot; with 5-8
            -- players the shot is the victim instead (the seat the host was just sent to).
            if type(camera) == 'string' and string.find(camera, '^CAMERA_PIE_THROW_%d$') and eight()
               and M.pieSeat and seatShot(M.pieSeat, M.startAnimation) then
                return
            end
            return M.setCamera(camera, ...)
        end
        Studio.SetCamera = M.studioSetCamera
    end
    if type(ModelAnimation) == 'table' and type(ModelAnimation.StartAnimation) == 'function'
       and ModelAnimation.StartAnimation ~= M.modelStartAnimation and M.setCamera then
        M.startAnimation = ModelAnimation.StartAnimation
        M.modelStartAnimation = function(model, animation, ...)
            if model == 'CAMERA_PASSTHEBOMB' and eight() and type(animation) == 'string' then
                -- ..._P01 (the seat) or ..._P01_P05 (from, to): show the last seat.
                local seat
                for digits in (string.gmatch or string.gfind)(animation, '_P(%d%d)') do
                    seat = tonumber(digits)
                end
                if seat then
                    M.lastBombSeat = seat
                    if seatShot(seat, M.startAnimation) then return end
                elseif string.find(animation, 'PASSTHEBOMB', 1, true) then
                    return -- the camera shake belongs to the 4-player camera rig
                end
            end
            return M.startAnimation(model, animation, ...)
        end
        ModelAnimation.StartAnimation = M.modelStartAnimation
    end
end
