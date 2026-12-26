#pragma once

#include <filesystem>
#include <string>
#include <vector>

namespace inkbeat {

std::filesystem::path pathFromUtf8(const std::string& s);
std::string utf8FromPath(const std::filesystem::path& p);
std::vector<std::string> utf8Args(int argc, char** argv);

}
